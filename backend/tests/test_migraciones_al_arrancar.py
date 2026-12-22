"""Al arrancar, dos cabezas de alembic no tiran el servidor (app/core/migraciones.py, 22/12/2026).

Si se publican dos ramas que cuelgan su migración de la misma, `upgrade head` falla y el servidor queda en 503. Se
suben las dos (`heads`) y queda el error en el log; cualquier otro error de alembic sigue cortando.
"""
import pytest

from app.core import migraciones


class _Alembic:
    def __init__(self, error=None):
        self.error = error
        self.pedidos = []

    def __call__(self, cfg, destino):
        self.pedidos.append(destino)
        if destino == "head" and self.error:
            raise self.error


def test_con_una_cabeza_sube_a_head():
    a = _Alembic()
    assert migraciones.subir(object(), a) == "head" and a.pedidos == ["head"]


def test_con_varias_cabezas_sube_todas():
    from alembic.util.exc import CommandError

    a = _Alembic(CommandError("Multiple head revisions are present for given argument 'head'; please specify a "
                              "specific target revision, '<branchname>@head' to narrow to a specific head, or "
                              "'heads' for all heads"))
    assert migraciones.subir(object(), a) == "heads" and a.pedidos == ["head", "heads"]


def test_otro_error_sigue_cortando():
    from alembic.util.exc import CommandError

    a = _Alembic(CommandError("Can't locate revision identified by '0999'"))
    with pytest.raises(CommandError):
        migraciones.subir(object(), a)
    assert a.pedidos == ["head"]
