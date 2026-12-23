"""«Hojas Amarillas» tiene tope de 50 en la base (H-186).

Antes, 51 letras llegaban crudas a Postgres, que respondía 500: el local veía
«Error al guardar» y perdía lo escrito. Ahora el PATCH lo frena con un 422
legible, sin tocar la fila ni hacer commit. Sin base: una de mentira.
"""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.routes import redexpres
from app.api.routes.redexpres import PlanillaRowUpdate, update_row
from app.services import redexpres_estructura as est


class _Res:
    def __init__(s, r):
        s.r = r

    def scalar_one_or_none(s):
        return s.r


class _Db:
    def __init__(s, r):
        s.r = r
        s.commit_llamado = False

    async def execute(s, *a, **k):
        return _Res(s.r)

    async def commit(s):
        s.commit_llamado = True

    async def refresh(s, *a, **k):
        pass


_GESTOR = SimpleNamespace(is_superuser=True, permissions=[], id=1)


@pytest.fixture(autouse=True)
def _estructura(monkeypatch):
    async def _por_defecto(db, year, month):
        return est.por_defecto()

    monkeypatch.setattr(redexpres, "_estructura_de", _por_defecto)
    monkeypatch.setattr(redexpres, "_row_to_dict", lambda row, can_edit: {"hojas_amarillas": row.hojas_amarillas})


def _patch(db, update):
    return asyncio.run(update_row(2026, 12, "Local de Prueba", update, db=db, current_user=_GESTOR))


def test_51_letras_da_422_y_no_toca_la_fila():
    fila = SimpleNamespace(confirmado=False, hojas_amarillas="anterior", extras={}, updated_by_id=None)
    db = _Db(fila)
    with pytest.raises(HTTPException) as e:
        _patch(db, PlanillaRowUpdate(hojas_amarillas="a" * 51))
    assert e.value.status_code == 422
    assert e.value.detail == "«Hojas Amarillas» admite hasta 50 caracteres"
    assert fila.hojas_amarillas == "anterior"
    assert not db.commit_llamado


def test_50_letras_se_guardan():
    fila = SimpleNamespace(confirmado=False, hojas_amarillas=None, extras={}, updated_by_id=None)
    db = _Db(fila)
    _patch(db, PlanillaRowUpdate(hojas_amarillas="b" * 50))
    assert fila.hojas_amarillas == "b" * 50
    assert db.commit_llamado
