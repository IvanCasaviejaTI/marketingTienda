"""Lo de Tienda, a mano (Ivan, 14/12/2026: «secreto total… nadie puede entrar
a la plataforma de golpe y encontrarse con que eso está libre para el uso»).

- Los productos de Tienda (`precios.productos_ti`) y las listas de monitoreo
  (`precios.listas`) no vienen con ningún rol, ni con Admin, salvo el
  Superadmin (que tiene todo): se tildan a mano.
- La 0111 se los saca a las filas de Admin y Usuario en `roles` (la plantilla
  de las cuentas nuevas) y no toca a nadie: quien los tenía, los sigue teniendo.
- Se siguen pudiendo tildar desde Administración (no son SOLO_A_MANO, que
  además deja la cuenta editable solo por el Superadmin).
"""
import importlib.util
import pathlib

from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES, LO_DE_TIENDA, SOLO_A_MANO

_MIGRACION = pathlib.Path(__file__).resolve().parent.parent / "migrations" / "versions" / "0111_lo_de_tienda_a_mano.py"


def _migracion():
    spec = importlib.util.spec_from_file_location("migracion_0111", _MIGRACION)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_ningun_rol_trae_lo_de_tienda():
    assert LO_DE_TIENDA == {"precios.productos_ti", "precios.listas"}
    assert LO_DE_TIENDA <= set(ALL_PERMISSIONS)
    # El Superadmin tiene todo (y pasa por encima de los permisos igual).
    for rol in DEFAULT_ROLES:
        if rol["name"] != "Superadmin":
            assert not LO_DE_TIENDA & set(rol["permissions"]), rol["name"]


def test_admin_trae_todo_lo_demas():
    admin = next(r for r in DEFAULT_ROLES if r["name"] == "Admin")
    assert set(admin["permissions"]) == set(ALL_PERMISSIONS) - SOLO_A_MANO - LO_DE_TIENDA


def test_se_sigue_pudiendo_tildar_en_administracion():
    assert not LO_DE_TIENDA & SOLO_A_MANO


def test_la_migracion_saca_lo_de_tienda_de_los_roles_y_nada_mas():
    m = _migracion()
    assert (m.revision, m.down_revision) == ("0111", "0110")
    assert set(m.PERMISOS) == LO_DE_TIENDA and m.ROLES == ("Admin", "Usuario")
    antes = ["precios.search", "precios.listas", "calendario.view", "precios.productos_ti", "ai.dona_tina"]
    assert m.sin_lo_de_tienda(antes) == ["precios.search", "calendario.view", "ai.dona_tina"]
    assert m.sin_lo_de_tienda(None) == []
    # Para volver atrás: se agregan al final, sin repetir.
    assert m.con_lo_de_tienda(["precios.search"]) == ["precios.search", "precios.productos_ti", "precios.listas"]
    assert m.con_lo_de_tienda(["precios.listas"]) == ["precios.listas", "precios.productos_ti"]


def test_la_migracion_no_toca_a_las_personas():
    texto = _MIGRACION.read_text(encoding="utf-8")
    assert "users" not in texto.split('"""', 2)[2]
