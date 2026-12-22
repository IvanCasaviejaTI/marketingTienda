"""Los mundos (la plataforma entera, separada por negocio) y las tareas
asignadas de una acción.

Pedido de Ivan (12/11/2026): "Los mundos tienen que ser de toda la plataforma.
La persona que entra a ese mundo va a ver todo hecho para ese mundo... una
persona que tenga acceso a un solo mundo va directamente al único que tiene",
y que quien lidera pueda crear tareas y subtareas en cada acción y
asignárselas a cada persona.

Lo que se fija acá es lo que no depende de la base: quién abre qué mundo, a
qué profundidad puede colgar una tarea y qué dice el aviso.
"""
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.routes.calendario import (
    BarraNueva, TareaCambios, TareaNueva,
    mensaje_de_asignacion, mensaje_de_responsable, mensaje_de_tarea_hecha, referencia_de_tarea, repartir_orden,
)
from app.core.mundos import (
    MUNDO_POR_DEFECTO, MUNDOS, exigir_mundo, mundos_de, mundos_iniciales, mundos_que_no_puede_dar,
    puede_abrir,
)
from app.services.calendario_avisos import puede_recibir_el_aviso
from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES


def _persona(mundos=None, superuser=False):
    return SimpleNamespace(mundos=mundos, is_superuser=superuser)


# --- Mundos ----------------------------------------------------------------

def test_los_cinco_mundos_y_el_de_siempre():
    assert list(MUNDOS) == ["tienda_inglesa", "tienda_express", "redexpres", "tienda_viajes", "tienda_farma"]
    assert MUNDO_POR_DEFECTO == "tienda_inglesa"


def test_cada_uno_abre_solo_los_suyos():
    assert mundos_de(_persona(["redexpres"])) == ["redexpres"]
    assert not puede_abrir(_persona(["redexpres"]), "tienda_inglesa")


def test_nadie_queda_sin_mundo():
    """Sin mundo no se puede entrar a la plataforma: a quien todavía no se le
    asignó ninguno le toca Tienda Inglesa, que es donde estaba todo."""
    assert mundos_de(_persona(None)) == ["tienda_inglesa"]
    assert mundos_de(_persona([])) == ["tienda_inglesa"]
    assert mundos_de(_persona(["mundo_viejo"])) == ["tienda_inglesa"]


def test_un_superadmin_abre_todos():
    assert mundos_de(_persona([], superuser=True)) == list(MUNDOS)


def test_los_mundos_salen_en_el_orden_del_selector():
    assert mundos_de(_persona(["redexpres", "tienda_inglesa"])) == ["tienda_inglesa", "redexpres"]


def test_un_mundo_que_ya_no_existe_se_ignora():
    assert mundos_de(_persona(["tienda_inglesa", "mundo_viejo"])) == ["tienda_inglesa"]


def test_pedir_un_mundo_ajeno_es_403_y_uno_inventado_422():
    with pytest.raises(HTTPException) as ajeno:
        exigir_mundo(_persona(["redexpres"]), "tienda_inglesa")
    assert ajeno.value.status_code == 403
    with pytest.raises(HTTPException) as inventado:
        exigir_mundo(_persona(superuser=True), "no_existe")
    assert inventado.value.status_code == 422


# --- Con qué mundos arranca cada uno (la regla de la migración 0060) --------

def test_quien_usaba_la_plataforma_queda_en_tienda_inglesa():
    assert mundos_iniciales(["calendario.view", "cenefas.view"]) == ["tienda_inglesa"]


def test_quien_no_tiene_ningun_permiso_tambien():
    """Entra a algo (Don Tino, la ayuda, su perfil): necesita un mundo."""
    assert mundos_iniciales([]) == ["tienda_inglesa"]
    assert mundos_iniciales(None) == ["tienda_inglesa"]


@pytest.mark.parametrize("permiso", ["redexpres.view", "redexpres.manage"])
def test_quien_tiene_algo_de_redexpres_no_pierde_la_planilla(permiso):
    """La planilla de pedidos pasa a verse solo dentro de Redexpres: quien la
    usaba tiene que quedar adentro."""
    assert mundos_iniciales(["calendario.view", permiso]) == ["tienda_inglesa", "redexpres"]


def test_quien_solo_es_de_redexpres_queda_solo_en_redexpres():
    assert mundos_iniciales(["redexpres.view"]) == ["redexpres"]


def test_un_login_de_sucursal_entra_solo_a_redexpres():
    assert mundos_iniciales([], es_sucursal_de_redexpres=True) == ["redexpres"]


def test_un_login_de_sucursal_con_permisos_de_redexpres_tambien():
    assert mundos_iniciales(["redexpres.view"], es_sucursal_de_redexpres=True) == ["redexpres"]


def test_alguien_del_equipo_con_un_local_asignado_no_pierde_tienda_inglesa():
    """Quien trabaja en Tienda Inglesa y se asignó un local (para probar "Mi
    pedido", por ejemplo) suma Redexpres; no se queda solo con Redexpres."""
    assert mundos_iniciales(["calendario.view", "cenefas.view"], es_sucursal_de_redexpres=True) == [
        "tienda_inglesa", "redexpres",
    ]
    assert mundos_iniciales(list(ALL_PERMISSIONS), es_sucursal_de_redexpres=True) == ["tienda_inglesa", "redexpres"]


def test_un_login_de_sucursal_con_don_tino_queda_solo_en_redexpres():
    """Así son los 60 de producción (copia del 15/11/2026): solo ai.don_tino.
    Don Tino está en todos los mundos: no los hace de Tienda Inglesa."""
    assert mundos_iniciales(["ai.don_tino"], es_sucursal_de_redexpres=True) == ["redexpres"]
    assert mundos_iniciales(["ai.don_tino", "redexpres.view"], es_sucursal_de_redexpres=True) == ["redexpres"]


def test_sin_local_don_tino_solo_es_tienda_inglesa_como_siempre():
    assert mundos_iniciales(["ai.don_tino"]) == ["tienda_inglesa"]


def test_los_otros_mundos_no_se_le_dan_a_nadie_solos():
    todos = list(ALL_PERMISSIONS)
    assert mundos_iniciales(todos) == ["tienda_inglesa", "redexpres"]


def test_la_migracion_reparte_con_la_misma_regla():
    """La 0060 lleva su propia copia de la regla (una migración no puede
    cambiar si mañana cambia el código): hoy tienen que decir lo mismo."""
    import importlib.util
    import pathlib

    ruta = pathlib.Path(__file__).resolve().parent.parent / "migrations" / "versions" / "0060_mundos_y_tareas.py"
    spec = importlib.util.spec_from_file_location("m0060", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    for permisos in ([], ["calendario.view"], ["redexpres.view"], ["cenefas.view", "redexpres.manage"],
                     ["ai.don_tino"], ["ai.don_tino", "redexpres.view"], ["ai.don_tino", "calendario.view"],
                     list(ALL_PERMISSIONS)):
        for sucursal in (False, True):
            assert modulo._mundos_iniciales(permisos, sucursal) == mundos_iniciales(permisos, sucursal)


# --- Quién puede dar qué mundo (panel de administración) -------------------

def test_nadie_da_un_mundo_al_que_no_entra():
    admin_de_ti = _persona(["tienda_inglesa"])
    assert mundos_que_no_puede_dar(admin_de_ti, ["tienda_inglesa"], ["tienda_inglesa", "tienda_farma"]) == ["tienda_farma"]


def test_tampoco_a_si_mismo():
    yo = _persona(["tienda_inglesa"])
    assert mundos_que_no_puede_dar(yo, yo.mundos, ["tienda_inglesa", "redexpres"]) == ["redexpres"]


def test_dar_uno_propio_o_sacar_siempre_se_puede():
    admin = _persona(["tienda_inglesa", "redexpres"])
    assert mundos_que_no_puede_dar(admin, ["tienda_inglesa"], ["tienda_inglesa", "redexpres"]) == []
    assert mundos_que_no_puede_dar(admin, ["tienda_inglesa", "tienda_farma"], ["tienda_inglesa"]) == []


def test_lo_que_la_persona_ya_tenia_no_cuenta_como_darlo():
    """Editar a alguien que ya entra a Farma no exige entrar a Farma."""
    admin_de_ti = _persona(["tienda_inglesa"])
    assert mundos_que_no_puede_dar(admin_de_ti, ["tienda_inglesa", "tienda_farma"], ["tienda_inglesa", "tienda_farma"]) == []


def test_el_superadmin_da_cualquiera():
    assert mundos_que_no_puede_dar(_persona([], superuser=True), [], list(MUNDOS)) == []


# --- A quién le sale un recordatorio --------------------------------------------

def _con_calendario(mundos, activo=True):
    return SimpleNamespace(mundos=mundos, is_superuser=False, is_active=activo, permissions=["calendario.view"])


def test_el_recordatorio_sale_a_quien_entra_al_mundo_de_la_accion():
    assert puede_recibir_el_aviso(_con_calendario(["redexpres"]), "redexpres")


def test_no_sale_a_quien_le_sacaron_ese_mundo():
    assert not puede_recibir_el_aviso(_con_calendario(["tienda_inglesa"]), "redexpres")


def test_ni_a_quien_le_sacaron_el_calendario_o_la_cuenta():
    sin_calendario = SimpleNamespace(mundos=["redexpres"], is_superuser=False, is_active=True, permissions=[])
    assert not puede_recibir_el_aviso(sin_calendario, "redexpres")
    assert not puede_recibir_el_aviso(_con_calendario(["redexpres"], activo=False), "redexpres")
    assert not puede_recibir_el_aviso(None, "redexpres")


def test_una_barra_sin_mundo_es_de_tienda_inglesa():
    """El front de antes de los mundos no lo manda: lo suyo sigue cayendo en
    el único calendario que había."""
    b = BarraNueva(id="br-1", seccion="comercial", banda="MEGA EVENTO", nombre="Ciberlunes",
                   desde=date(2026, 11, 2), hasta=date(2026, 11, 4))
    assert b.mundo == "tienda_inglesa"


# --- Tareas ----------------------------------------------------------------

def test_el_aviso_del_responsable_dice_quien_la_hace():
    # 0090: quien la lleva por Tienda no la hace; el aviso lo dice.
    m = mensaje_de_responsable("Lucía", "Ciberlunes - Banners", "Ciberlunes", "Publicis", date(2026, 11, 26),
                               hoy=date(2026, 11, 1))
    assert m == "Lucía te dejó de responsable de «Ciberlunes - Banners» en Ciberlunes (la hace Publicis). Vence el 26/11."
    assert mensaje_de_responsable("Lucía", "X", "", None, None) == "Lucía te dejó de responsable de «X» en una acción."


def test_ordenar_reusa_los_mismos_lugares():
    # Arrastradas (20/11/2026): las hermanas se reparten los lugares que ya
    # tenían, así ninguna otra tarea de la acción se mueve.
    assert repartir_orden({"a": 2, "b": 5, "c": 9}, ["c", "a", "b"]) == {"c": 2, "a": 5, "b": 9}
    # Lugares repetidos (nacieron juntas): pasan a ser seguidos desde el menor.
    assert repartir_orden({"a": 3, "b": 3, "c": 3}, ["b", "c", "a"]) == {"b": 3, "c": 4, "a": 5}


def test_una_tarea_sin_titulo_no_se_guarda():
    with pytest.raises(ValidationError):
        TareaNueva(id="ta-1", titulo="   ")


def test_solo_viaja_lo_que_cambio():
    assert TareaCambios(estado="hecha").model_fields_set == {"estado"}
    # Sacarle la persona es mandarla en null: tiene que distinguirse de no mandarla.
    assert TareaCambios(asignadoA=None).model_fields_set == {"asignadoA"}


def test_un_estado_que_no_existe_no_se_guarda():
    with pytest.raises(ValidationError):
        TareaCambios(estado="publicado")


def test_el_aviso_de_asignacion_dice_quien_que_y_donde():
    texto = mensaje_de_asignacion("Ana", "Arte mobile", "Ciberlunes", date(2026, 11, 20), hoy=date(2026, 11, 1))
    assert texto == "Ana te asignó una tarea en Ciberlunes: Arte mobile. Vence el 20/11."
    assert "Vence" not in mensaje_de_asignacion("Ana", "Arte mobile", "Ciberlunes", None)


def test_el_aviso_de_tarea_terminada():
    assert mensaje_de_tarea_hecha("Ivan", "Arte mobile", "Ciberlunes") == \
        "Ivan terminó la tarea «Arte mobile» de Ciberlunes."


def test_la_referencia_empieza_por_la_accion():
    """La campanita abre la ficha con lo que hay antes del primer ':'."""
    assert referencia_de_tarea("br-9", "ta-3").split(":")[0] == "br-9"


def test_el_permiso_de_tareas_existe_y_no_lo_trae_el_rol_usuario():
    assert "calendario.tareas" in ALL_PERMISSIONS
    usuario = next(r for r in DEFAULT_ROLES if r["name"] == "Usuario")
    assert "calendario.tareas" not in usuario["permissions"]


# --- Fechas con el año a medio escribir (15/11/2026) ----------------------------
# El campo de fecha del navegador manda el año mientras se tipea: 0002, 0020,
# 0202, 2026. Ninguna de las intermedias tiene que quedar guardada.

@pytest.mark.parametrize("anio", [2, 20, 202, 1999, 2101])
def test_una_fecha_con_el_anio_a_medio_escribir_no_entra(anio):
    with pytest.raises(ValidationError):
        TareaCambios(vence=date(anio, 12, 20))
    with pytest.raises(ValidationError):
        BarraNueva(id="br-1", seccion="comercial", banda="X", nombre="Y",
                   desde=date(anio, 1, 1), hasta=date(2026, 1, 2))


def test_una_fecha_de_verdad_entra_y_sacar_el_vencimiento_tambien():
    assert TareaCambios(vence=date(2026, 12, 20)).vence == date(2026, 12, 20)
    assert TareaCambios(vence=None).vence is None
    assert TareaNueva(id="t-1", titulo="x", vence=date(2000, 1, 1)).vence.year == 2000
