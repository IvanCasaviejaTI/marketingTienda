"""Qué avisos muestra la campanita a cada persona.

Cada aviso se vuelve a filtrar por el permiso de su módulo al leerlo. El
28/09/2026 los recordatorios del calendario (origen "calendario_aviso") no
estaban en la lista y caían en la regla por defecto, que pide precios.search:
a quien tenía el calendario pero no el buscador de precios no le llegaban.
Lo que se fija acá es que cada tipo de aviso pida SU permiso.
"""
from types import SimpleNamespace

import pytest

from app.api.routes.watchlist import _notif_visible
from app.services.calendario_avisos import ORIGEN as ORIGEN_RECORDATORIO
from app.services.redexpres_avisos import ORIGEN_REABIERTO, ORIGEN as ORIGEN_MES_ABIERTO


def _usuario(*permisos, super_=False):
    return SimpleNamespace(is_superuser=super_, permissions=list(permisos))


def _aviso(origen):
    return SimpleNamespace(origen_tipo=origen)


def test_el_recordatorio_del_calendario_le_llega_a_quien_ve_el_calendario():
    assert _notif_visible(_usuario("calendario.view"), _aviso(ORIGEN_RECORDATORIO))


def test_no_hace_falta_el_buscador_de_precios_para_ver_un_recordatorio():
    assert _notif_visible(_usuario("calendario.view", "calendario.edit"), _aviso("calendario_aviso"))


def test_sin_el_calendario_no_se_ve_el_recordatorio():
    assert not _notif_visible(_usuario("precios.search"), _aviso("calendario_aviso"))


def test_la_tarea_asignada_le_llega_a_quien_solo_ve_el_calendario():
    """15/11/2026: el aviso de una tarea (asignada o terminada) caía en la
    regla de precios.search, igual que pasó con los recordatorios. A quien
    diseña, que solo tiene el calendario, no le llegaba que le asignaron algo."""
    assert _notif_visible(_usuario("calendario.view"), _aviso("calendario_tarea"))


def test_el_origen_de_las_tareas_es_el_que_escribe_el_calendario():
    from app.api.routes.calendario import TIPO_TAREA
    assert _notif_visible(_usuario("calendario.view"), _aviso(TIPO_TAREA))


@pytest.mark.parametrize("origen", ["calendario_accion", "calendario_header", "calendario_aviso", "calendario_tarea"])
def test_todo_lo_del_calendario_pide_el_calendario(origen):
    assert _notif_visible(_usuario("calendario.view"), _aviso(origen))
    assert not _notif_visible(_usuario("precios.search"), _aviso(origen))


def test_las_alertas_de_campanas_piden_medios():
    assert _notif_visible(_usuario("analytics.view"), _aviso("campaign_alert"))
    assert not _notif_visible(_usuario("calendario.view"), _aviso("campaign_alert"))


def test_los_cambios_de_precio_piden_las_listas():
    """Los avisos de las listas de monitoreo, con la casilla de las Listas
    (03/12/2026; antes, la de Buscar precios)."""
    assert _notif_visible(_usuario("precios.listas"), _aviso(None))
    assert not _notif_visible(_usuario("precios.search"), _aviso(None))
    assert not _notif_visible(_usuario("calendario.view"), _aviso(None))


def test_lo_de_las_tarjetas_llega_con_cualquiera_de_las_tres_pantallas():
    for permiso in ("calendario.view", "tareas.view", "tablero.view"):
        assert _notif_visible(_usuario(permiso), _aviso("calendario_tarea")), permiso
        assert _notif_visible(_usuario(permiso), _aviso("calendario_entrega")), permiso
    # Lo de las acciones, solo con el calendario.
    assert _notif_visible(_usuario("calendario.view"), _aviso("calendario_aviso"))
    assert not _notif_visible(_usuario("tareas.view", "tablero.view"), _aviso("calendario_aviso"))


def test_el_superadmin_ve_todo():
    for origen in ("calendario_aviso", "campaign_alert", None, ORIGEN_MES_ABIERTO, ORIGEN_REABIERTO):
        assert _notif_visible(_usuario(super_=True), _aviso(origen))


@pytest.mark.parametrize("origen", [ORIGEN_MES_ABIERTO, ORIGEN_REABIERTO])
def test_el_aviso_de_mi_pedido_le_llega_al_local(origen):
    """H-161 (16/12/2026): «abrieron el pedido de diciembre» y «volvieron a
    abrir tu pedido» se le mandan solo a logins de locales, que no tienen
    permisos: caían en la regla de las Listas y el local no los veía nunca,
    aunque al equipo le decía «le llegó el aviso a 1 encargado»."""
    assert _notif_visible(_usuario(), _aviso(origen), es_sucursal=True)
    # Sin local asignado deja de verlos, como las fotos de colocación.
    assert not _notif_visible(_usuario(), _aviso(origen), es_sucursal=False)
    # Y no alcanza con la casilla de las Listas.
    assert not _notif_visible(_usuario("precios.listas"), _aviso(origen))


def test_el_comentario_de_packaging_llega_con_el_tablero_de_packaging():
    """31/12/2026: «Fulano comentó en el pedido…» abre la ficha en el tablero de
    Packaging. Sin su regla caía en la de las Listas y a Packaging no le llegaba."""
    from app.services.packaging_comentarios import ORIGEN
    assert _notif_visible(_usuario("packaging.tablero.view"), _aviso(ORIGEN))
    assert not _notif_visible(_usuario("packaging.pedido.view", "packaging.pedido.create"), _aviso(ORIGEN))
    assert not _notif_visible(_usuario("precios.listas"), _aviso(ORIGEN))
