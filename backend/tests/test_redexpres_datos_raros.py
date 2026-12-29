"""Redexpres: datos raros por la API dicen qué está mal, en vez de «Internal server error» (H-190).

Ramiro los encontró rompiendo la planilla el 23/12/2026: abrir un mes con `year: "abc"` o un año de 20 cifras, asignar
un local a una persona que no existe y un carácter nulo en «otros» daban 500; «otros» aceptaba 1 MB y `pinchos:
"1.000"` guardaba 1. También: una planilla vieja sin la marca «texto» en Hojas Amarillas la tomaba por cantidad.
Sin base: una de mentira.
"""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.routes import redexpres
from app.api.routes.redexpres import PlanillaRowUpdate, update_row
from app.services import redexpres_estructura as est

_GESTOR = SimpleNamespace(is_superuser=True, permissions=[], id=1)


class _Res:
    def __init__(s, r):
        s.r = r

    def scalar_one_or_none(s):
        return s.r


class _Db:
    def __init__(s, fila=None, usuario=None):
        s.fila, s.usuario = fila, usuario
        s.commits = 0
        s.agregados = []
        s.gets = []

    async def execute(s, *a, **k):
        return _Res(s.fila)

    async def get(s, _modelo, id_):
        s.gets.append(id_)
        return s.usuario if s.usuario is not None and s.usuario.id == id_ else None

    def add(s, objeto):
        s.agregados.append(objeto)

    async def commit(s):
        s.commits += 1

    async def refresh(s, objeto):
        objeto.id = getattr(objeto, "id", None) or 50


def _llamar(corrutina):
    try:
        return asyncio.run(corrutina)
    except HTTPException as e:
        return e


@pytest.fixture
def estructura(monkeypatch):
    """La planilla del mes: la de siempre, salvo que la prueba la cambie."""
    actual = {"est": est.por_defecto()}

    async def _de(db, year, month):
        return actual["est"]

    monkeypatch.setattr(redexpres, "_estructura_de", _de)
    monkeypatch.setattr(redexpres, "_row_to_dict", lambda row, can_edit: {"ok": True})
    return actual


def _fila(**valores):
    return SimpleNamespace(**{"confirmado": False, "extras": {}, "updated_by_id": None, "pinchos": None,
                              "otros": None, "hojas_amarillas": None, **valores})


def _patch(fila, **cambios):
    db = _Db(fila)
    return _llamar(update_row(2026, 12, "Nativo Florida", PlanillaRowUpdate(**cambios), db=db,
                              current_user=_GESTOR)), db


# ---------------------------------------------------------------------------
# Abrir un mes
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("year, month", [("abc", 12), (None, 12), (10**20, 1), (2023, 12), (2027, 13), (2027, 0),
                                         (2027, 2.5), (True, 1), ("9" * 5000, 1), ("²", 1), ([2027], 1)])
def test_un_mes_raro_no_se_abre_y_dice_por_que(year, month):
    db = _Db()
    res = _llamar(redexpres.crear_mes({"year": year, "month": month}, db=db, current_user=_GESTOR))
    assert isinstance(res, HTTPException) and res.status_code == 400
    assert res.detail == "Ese mes no es válido: el mes va del 1 al 12 y el año, de 2024 a 2100"
    assert db.agregados == [] and db.commits == 0


def test_el_anio_y_el_mes_pueden_llegar_como_texto():
    assert redexpres._periodo("2027", " 1 ") == (2027, 1)
    assert redexpres._periodo(2026, 12) == (2026, 12)


def test_guardar_la_planilla_de_un_mes_raro_tampoco():
    res = _llamar(redexpres.put_estructura(1999, 12, est.por_defecto(), db=_Db(), current_user=_GESTOR))
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# Cargar el pedido
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("valor", ["1.000", "12", 2.5, True, -1])
def test_una_cantidad_que_no_es_un_entero_no_se_guarda_convertida(estructura, valor):
    fila = _fila(pinchos=7)
    res, db = _patch(fila, pinchos=valor)
    assert isinstance(res, HTTPException) and res.status_code == 422
    assert res.detail == "«Pinchos» tiene que ser un número entero desde 0"
    assert db.commits == 0


def test_una_cantidad_entera_se_guarda(estructura):
    fila = _fila()
    res, db = _patch(fila, pinchos=12)
    assert res == {"ok": True} and fila.pinchos == 12 and db.commits == 1


def test_una_columna_sin_tope_igual_tiene_techo(estructura):
    for grupo in estructura["est"]["grupos"]:
        for col in grupo["cols"]:
            col.pop("max", None)
    fila = _fila()
    res, db = _patch(fila, pinchos=10**20)
    assert res.status_code == 422 and res.detail == "«Pinchos» no puede pasar de 100000"
    assert db.commits == 0
    res, db = _patch(fila, pinchos=100000)
    assert res == {"ok": True} and fila.pinchos == 100000


def test_notas_con_un_caracter_nulo_dan_422_y_no_500(estructura):
    fila = _fila(otros="antes")
    res, db = _patch(fila, otros="traer\x00 más")
    assert res.status_code == 422
    assert res.detail == "«Notas libres» tiene un carácter que no se puede guardar: escribilo de nuevo"
    assert db.commits == 0


def test_notas_de_un_mega_no_entran(estructura):
    fila = _fila()
    res, db = _patch(fila, otros="x" * 1_000_000)
    assert res.status_code == 422 and res.detail == "«Notas libres» admite hasta 1000 caracteres"
    res, db = _patch(fila, otros="x" * 1000)
    assert res == {"ok": True} and len(fila.otros) == 1000


def test_hojas_amarillas_con_un_caracter_nulo_tampoco(estructura):
    res, db = _patch(_fila(), hojas_amarillas="10\x00")
    assert res.status_code == 422 and "no se puede guardar" in res.detail


def test_una_columna_nueva_de_texto_con_un_caracter_nulo_tampoco(estructura):
    estructura["est"]["grupos"][0]["cols"].append({"key": "x_notas", "label": "Notas extra", "texto": True})
    res, db = _patch(_fila(), extras={"x_notas": "a\x00b"})
    assert res.status_code == 422
    assert res.detail == "«Notas extra» tiene un carácter que no se puede guardar: escribilo de nuevo"


def test_hojas_amarillas_es_texto_aunque_la_planilla_guardada_no_lo_diga(estructura):
    for grupo in estructura["est"]["grupos"]:
        for col in grupo["cols"]:
            if col["key"] == "hojas_amarillas":
                col.pop("texto")
    fila = _fila()
    res, db = _patch(fila, hojas_amarillas="20 hojas")
    assert res == {"ok": True} and fila.hojas_amarillas == "20 hojas"


def test_los_nombres_de_la_planilla_no_guardan_caracteres_nulos():
    nueva = est.validar({"grupos": [{"label": "Ofer\x00tas", "cols": [{"label": "Pin\x00chos", "max": 5}]}]})
    assert nueva["grupos"][0]["label"] == "Ofertas"
    assert nueva["grupos"][0]["cols"][0]["label"] == "Pinchos"


# ---------------------------------------------------------------------------
# Asignar un local
# ---------------------------------------------------------------------------

def test_asignar_a_una_persona_que_no_existe_es_404():
    db = _Db()
    res = _llamar(redexpres.create_asignacion({"user_id": 999, "local_nombre": "Nativo Florida"}, db=db,
                                              current_user=_GESTOR))
    assert res.status_code == 404 and res.detail == "No existe esa persona"
    assert db.agregados == [] and db.commits == 0


@pytest.mark.parametrize("user_id", [10**20, -3])
def test_un_id_fuera_de_rango_ni_se_busca(user_id):
    db = _Db()
    res = _llamar(redexpres.create_asignacion({"user_id": user_id, "local_nombre": "Nativo Florida"}, db=db,
                                              current_user=_GESTOR))
    assert res.status_code in (400, 404) and db.gets == []


@pytest.mark.parametrize("datos", [{"user_id": "abc", "local_nombre": "Nativo Florida"}, {"local_nombre": "Gatti (600)"},
                                   {"user_id": 5}])
def test_sin_persona_o_sin_local_dice_que_falta(datos):
    res = _llamar(redexpres.create_asignacion(datos, db=_Db(), current_user=_GESTOR))
    assert res.status_code == 400 and res.detail == "Falta elegir la persona y el local"


def test_un_local_que_no_es_texto_no_revienta():
    res = _llamar(redexpres.create_asignacion({"user_id": 5, "local_nombre": ["Gatti (600)"]}, db=_Db(),
                                              current_user=_GESTOR))
    assert res.status_code == 400 and res.detail == "Local no válido"


def test_asignar_a_una_persona_que_existe_anda():
    persona = SimpleNamespace(id=5, permissions=[], mundos=["tienda_inglesa"])
    db = _Db(usuario=persona)
    res = _llamar(redexpres.create_asignacion({"user_id": "5", "local_nombre": "Gatti (600)"}, db=db,
                                              current_user=_GESTOR))
    assert res == {"id": 50, "user_id": 5, "local_nombre": "Gatti (600)"}
    assert persona.mundos == ["redexpres"] and db.commits == 1
