"""El estado de un lote de cenefas no deja de estar «en curso» por un error.

Ramiro (29/12/2026): un lote con un Excel vacío y uno bueno dejaba el bueno
«en cola» para siempre en la revisión. get_lote devolvía «parcial» apenas una
cenefa daba error, aunque otras siguieran pendientes, y la pantalla deja de
consultar cuando el lote sale de «running».
"""
import pytest

from app.api.routes.cenefas_v2 import _estado_del_lote


@pytest.mark.parametrize("en_curso", ["pending", "running"])
def test_un_error_no_corta_el_lote_mientras_otra_sigue(en_curso):
    assert _estado_del_lote({"error", en_curso}) == "running"
    assert _estado_del_lote({"error", "preview", en_curso}) == "running"


def test_parcial_y_error_cuando_ya_no_queda_nada_en_curso():
    assert _estado_del_lote({"error", "preview"}) == "parcial"
    assert _estado_del_lote({"error", "done"}) == "parcial"
    assert _estado_del_lote({"error"}) == "error"


def test_los_estados_de_siempre():
    assert _estado_del_lote({"pending"}) == "running"
    assert _estado_del_lote({"preview", "running"}) == "running"
    assert _estado_del_lote({"preview"}) == "preview"
    assert _estado_del_lote({"preview", "done"}) == "preview"
    assert _estado_del_lote({"done"}) == "done"


def test_get_lote_usa_el_calculo():
    import inspect

    from app.api.routes import cenefas_v2

    assert "_estado_del_lote(" in inspect.getsource(cenefas_v2.get_lote)
