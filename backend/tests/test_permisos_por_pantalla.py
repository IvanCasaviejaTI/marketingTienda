"""Permisos por pantalla (Ivan, 03/12/2026: «todo tendría que tener sus
permisos, calendario, mis tareas, tablero»).

- Cada pantalla que compartía el permiso de otra tiene el suyo, y el servidor
  lo exige en las rutas de esa pantalla.
- Lo de adentro de una tarjeta se abre desde el Calendario, Mis tareas o el
  Tablero: alcanza con uno de los tres.
- La migración 0097 no le saca nada a nadie: quien tenía el permiso de antes
  recibe los nuevos; una cuenta externa, solo su tablero y Mis tareas.
"""
import importlib.util
import pathlib

import pytest

from app.core import externos
from app.models.role import (
    ALL_PERMISSIONS, DEFAULT_ROLES, LO_DE_TIENDA, PERMISOS_DEL_NUCLEO, PERMISOS_QUE_SE_SEPARARON, is_view_permission,
)

_MIGRACION = pathlib.Path(__file__).resolve().parent.parent / "migrations" / "versions" / "0097_permisos_por_pantalla.py"


def _migracion():
    spec = importlib.util.spec_from_file_location("migracion_0097", _MIGRACION)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


# ── El catálogo ──────────────────────────────────────────────────────────────

NUEVOS = [p for nuevos in PERMISOS_QUE_SE_SEPARARON.values() for p in nuevos]


def test_los_nuevos_estan_en_el_catalogo():
    for p in NUEVOS:
        assert p in ALL_PERMISSIONS, p


def test_la_migracion_separa_lo_mismo_que_el_modelo():
    assert _migracion()._SE_SEPARARON == PERMISOS_QUE_SE_SEPARARON


def test_lo_que_era_de_ver_sigue_siendo_de_ver():
    """Un Viewer (solo permisos «.view») que tenía el de antes puede tener los
    nuevos: si el de antes era «.view», los nuevos también."""
    for viejo, nuevos in PERMISOS_QUE_SE_SEPARARON.items():
        if is_view_permission(viejo):
            for nuevo in nuevos:
                assert is_view_permission(nuevo), (viejo, nuevo)


def test_el_rol_usuario_trae_los_nuevos_de_lo_que_ya_traia():
    # Menos lo de Tienda (14/12/2026): eso no viene con ningún rol.
    usuario = next(r for r in DEFAULT_ROLES if r["name"] == "Usuario")
    for viejo, nuevos in PERMISOS_QUE_SE_SEPARARON.items():
        if viejo in usuario["permissions"]:
            for nuevo in nuevos:
                if nuevo not in LO_DE_TIENDA:
                    assert nuevo in usuario["permissions"], (viejo, nuevo)


def test_el_nucleo_son_las_tres_pantallas_de_las_tarjetas():
    assert set(PERMISOS_DEL_NUCLEO) == {"calendario.view", "tareas.view", "tablero.view"}


# ── La migración ─────────────────────────────────────────────────────────────

def test_quien_tenia_el_de_antes_recibe_los_nuevos():
    m = _migracion()
    antes = ["calendario.view", "calendario.edit", "precios.search", "analytics.view", "cenefas.view", "ai.don_tino"]
    despues = m.con_los_nuevos(antes)
    assert despues[: len(antes)] == antes  # no se saca ni se reordena nada
    for p in NUEVOS:
        assert p in despues, p


def test_quien_no_tenia_nada_de_eso_queda_igual():
    m = _migracion()
    assert m.con_los_nuevos(["facturacion.view", "ai.finanzas"]) == ["facturacion.view", "ai.finanzas"]
    assert m.con_los_nuevos([]) == []
    assert m.con_los_nuevos(None) == []


def test_solo_el_calendario_da_mis_tareas_y_tablero_no_colocacion():
    m = _migracion()
    assert m.con_los_nuevos(["calendario.view"]) == ["calendario.view", "tareas.view", "tablero.view"]


def test_no_se_repite_lo_que_ya_tenia():
    m = _migracion()
    assert m.con_los_nuevos(["calendario.view", "tablero.view"]) == ["calendario.view", "tablero.view", "tareas.view"]


def test_una_externa_recibe_su_tablero_y_mis_tareas():
    """La agencia llega a Mis tareas desde la campanita (si su alcance está
    recortado): si no la recibiera, perdería algo el día del cambio."""
    m = _migracion()
    assert m.con_los_nuevos(["calendario.view"], externo=True) == ["calendario.view", "tareas.view", "tablero.view"]
    assert set(m._DE_EXTERNOS) == set(externos.PERMISOS_DE_EXTERNOS)


def test_una_externa_no_puede_tener_colocacion():
    class Agencia:
        es_externo = True
        is_superuser = False
        permissions = ["calendario.view", "tareas.view", "tablero.view", "colocacion.view"]

    assert externos.puede_tener(Agencia, "tablero.view") and externos.puede_tener(Agencia, "tareas.view")
    assert not externos.puede_tener(Agencia, "colocacion.view")
    assert externos.permisos_no_permitidos(Agencia.permissions) == ["colocacion.view"]
    # Aunque viniera de calendario.edit, la migración no se la da.
    m = _migracion()
    assert "colocacion.view" not in m.con_los_nuevos(["calendario.view", "calendario.edit"], externo=True)


# ── Lo que exige cada ruta ───────────────────────────────────────────────────

def _permisos_de(dependant) -> set[str]:
    """Los permisos que piden las dependencias de una ruta (los de
    require_permission / require_any_permission, leídos de su closure)."""
    encontrados: set[str] = set()
    pendientes = list(dependant.dependencies)
    while pendientes:
        d = pendientes.pop()
        pendientes.extend(d.dependencies)
        for celda in getattr(d.call, "__closure__", None) or ():
            valor = celda.cell_contents
            if isinstance(valor, str) and valor in ALL_PERMISSIONS:
                encontrados.add(valor)
            elif isinstance(valor, tuple) and all(isinstance(v, str) for v in valor):
                encontrados.update(v for v in valor if v in ALL_PERMISSIONS)
    return encontrados


@pytest.fixture(scope="module")
def rutas():
    from app.main import app
    from fastapi.routing import APIRoute

    tabla = {}

    def recorrer(rs):
        for r in rs:
            if isinstance(r, APIRoute):
                for metodo in r.methods:
                    tabla.setdefault((metodo, r.path), set()).update(_permisos_de(r.dependant))
            elif getattr(r, "original_router", None) is not None:  # FastAPI incluye los routers sin aplanarlos
                recorrer(r.original_router.routes)
            elif getattr(r, "routes", None):
                recorrer(r.routes)

    recorrer(app.routes)
    assert len(tabla) > 100, len(tabla)
    return tabla


def _ruta(rutas, metodo, final):
    candidatas = [(k, v) for k, v in rutas.items() if k[0] == metodo and k[1].endswith(final)]
    assert len(candidatas) == 1, (metodo, final, [k for k, _ in candidatas])
    return candidatas[0][1]


NUCLEO = set(PERMISOS_DEL_NUCLEO)


@pytest.mark.parametrize("metodo,final,esperado", [
    # Mis tareas y el Tablero: cada uno lo suyo.
    ("GET", "/calendario/mis-tareas", {"tareas.view"}),
    ("GET", "/calendario/mis-entregas", {"tareas.view"}),
    ("GET", "/calendario/entregas", {"tablero.view"}),
    ("GET", "/calendario/entregas/archivadas", {"tablero.view"}),
    ("GET", "/calendario/entregas/buscar", {"tablero.view"}),
    ("GET", "/calendario/entregas/metricas", {"tablero.view"}),
    ("POST", "/calendario/tareas/{tarea_id}/mover", {"tablero.view"}),
    # Lo de adentro de una tarjeta: con cualquiera de las tres.
    ("GET", "/calendario/tareas/{tarea_id}/entregas", NUCLEO),
    ("POST", "/calendario/tareas/{tarea_id}/comentarios", NUCLEO),
    ("POST", "/calendario/versiones/{version_id}/decision", NUCLEO),
    ("GET", "/calendario/tareas/{tarea_id}/adjuntos", NUCLEO),
    ("GET", "/calendario/personas", NUCLEO),
    ("PATCH", "/calendario/tareas/{tarea_id}", NUCLEO),
    # La grilla del calendario sigue con el suyo.
    ("GET", "/calendario/datos", {"calendario.view"}),
    # Colocación: la pantalla con su casilla; pedir y aprobar, con editar el calendario.
    ("GET", "/colocacion/resumen", {"colocacion.view"}),
    ("POST", "/colocacion/locales/{local_id}/aprobar", {"calendario.edit"}),
    # Convertidor y Diccionario.
    ("POST", "/tools/cenefas/convertidor/preview", {"cenefas.convertidor.view"}),
    ("GET", "/tools/cenefas/convertidor/descripciones", {"cenefas.convertidor.view", "cenefas.diccionario"}),
    # Medios: el Dashboard, GA4 y Campañas.
    ("GET", "/metrics/summary", {"analytics.view"}),
    ("GET", "/metrics/ga4-funnel", {"analytics.ga4.view"}),
    ("GET", "/metrics/", {"analytics.campanas.view"}),
    ("POST", "/metrics/sync", {"analytics.view", "analytics.campanas.view"}),
    # Comercial: Buscar precios, Listas y Productos Tienda Inglesa.
    ("GET", "/precios/buscar-vivo-stream", {"precios.search"}),
    ("GET", "/watchlist", {"precios.listas"}),
    ("POST", "/watchlist/{watchlist_id}/items", {"precios.listas"}),
    # Las listas livianas (09/12/2026): buscar, los cambios del link y la estrellita.
    ("GET", "/watchlist/buscar", {"precios.listas"}),
    ("GET", "/watchlist/cambios", {"precios.listas"}),
    ("GET", "/watchlist/seguidos", {"precios.listas"}),
    ("POST", "/productos-ti/buscar", {"precios.productos_ti"}),
    ("POST", "/productos-ti/fotos", {"precios.productos_ti"}),
])
def test_cada_ruta_pide_lo_de_su_pantalla(rutas, metodo, final, esperado):
    assert _ruta(rutas, metodo, final) == esperado


def test_ninguna_ruta_pide_todavia_calendario_view_para_el_tablero(rutas):
    """Ninguna ruta del tablero ni de Mis tareas quedó colgando del
    calendario: un permiso de pantalla nuevo que no exige nadie no sirve."""
    for (metodo, ruta), permisos in rutas.items():
        if ruta.endswith(("/entregas", "/entregas/archivadas", "/entregas/buscar", "/mis-tareas", "/mis-entregas")) \
                and metodo == "GET" and "/tareas/" not in ruta:
            assert "calendario.view" not in permisos, (metodo, ruta, permisos)
