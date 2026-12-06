import pytest
from pydantic import ValidationError

from app.api.routes.packaging import SolicitudNueva
from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES, SOLO_A_MANO
from app.api.routes.packaging import (
    PERMISO_CREAR, PERMISO_GESTIONAR, PERMISO_VER_PEDIDO, PERMISO_VER_TABLERO,
)


def _solicitud(**cambios):
    datos = {
        "producto": "Producto de prueba",
        "tipo_trabajo": "hacer_de_cero",
        "manual": "basico",
    }
    datos.update(cambios)
    return SolicitudNueva(**datos)


def test_campos_no_disponibles_al_inicio_pueden_quedar_vacios():
    solicitud = _solicitud()
    assert solicitud.troquel is None
    assert solicitud.legales is None
    assert solicitud.codigo_ean is None


def test_producto_se_limpia_y_no_acepta_espacios_solos():
    assert _solicitud(producto="  Producto  ").producto == "Producto"
    with pytest.raises(ValidationError, match="producto o la marca"):
        _solicitud(producto="   ")


def test_otros_requiere_descripcion():
    with pytest.raises(ValidationError, match="otro tipo de trabajo"):
        _solicitud(tipo_trabajo="otros")
    assert _solicitud(tipo_trabajo="otros", detalle_trabajo="Ajustar etiqueta").detalle_trabajo


def test_cantidad_de_octogonos_es_obligatoria_solo_si_tiene_octogonos():
    with pytest.raises(ValidationError, match="cuántos octógonos"):
        _solicitud(tiene_octogonos=True)
    assert _solicitud(tiene_octogonos=True, cantidad_octogonos=2).cantidad_octogonos == 2
    with pytest.raises(ValidationError, match="No indiques octógonos"):
        _solicitud(cantidad_octogonos=1)


def test_permisos_de_packaging_son_asignables_a_mano():
    permisos = {PERMISO_VER_PEDIDO, PERMISO_CREAR, PERMISO_VER_TABLERO, PERMISO_GESTIONAR}
    assert permisos <= set(ALL_PERMISSIONS)
    assert permisos <= SOLO_A_MANO
    for rol in DEFAULT_ROLES:
        if rol["name"] != "Superadmin":
            assert permisos.isdisjoint(rol["permissions"])
