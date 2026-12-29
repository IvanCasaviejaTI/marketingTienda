"""Datos mal formados por API: un 400 que dice qué está mal, nunca un 500 (H-205, Ramiro 29/12/2026).

Ramiro, por API en la copia: `POST /cenefas/v2/lotes` con `pares_json=["a"]` o `"templates": 5` daba 500; el preview
del Convertidor con multiplicador de banco "nan" daba 500, y aceptaba 0 o -1; un mapeo con el nombre en blanco se
guardaba sin nombre. Sin base: las rutas cortan antes de tocarla.
"""
import asyncio
import io
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException, UploadFile
from pydantic import ValidationError

from app.api.routes import cenefas_convertidor as conv
from app.api.routes import cenefas_v2

PERSONA = SimpleNamespace(id=1, is_superuser=False, permissions=["cenefas.generate"])


def _excel(nombre="a.xlsx", contenido=b"PK\x03\x04 cualquier cosa"):
    return UploadFile(file=io.BytesIO(contenido), filename=nombre)


def _crear_lote(pares_json: str):
    return asyncio.run(cenefas_v2.create_lote(
        BackgroundTasks(), None, excels=[_excel()], pares_json=pares_json, vigencia="", legales="",
        usar_legales=False, image_overrides_json="{}", current_user=PERSONA, db=None,
    ))


@pytest.mark.parametrize("pares", [
    '["a"]',
    '[{"excel": "a.xlsx", "templates": 5}]',
    '[{"excel": "a.xlsx", "templates": "abc"}]',
    '[{"excel": 3, "templates": []}]',
    '[{"excel": "a.xlsx", "templates": [{"id": 1}]}]',
    '[null]',
])
def test_un_lote_con_pares_mal_formados_da_400_y_no_500(pares):
    with pytest.raises(HTTPException) as e:
        _crear_lote(pares)
    assert e.value.status_code == 400
    assert "excel" in e.value.detail and "templates" in e.value.detail


def test_un_par_bien_formado_pasa():
    assert cenefas_v2._par_bien_formado({"excel": "a.xlsx", "templates": ["1", "2"]})
    assert cenefas_v2._par_bien_formado({"excel": "a.xlsx"})  # sin plantillas: se saltea, como siempre


def _preview(multiplicador):
    import json

    preview = getattr(conv.preview, "__wrapped__", conv.preview)  # sin el límite de pedidos por minuto
    return asyncio.run(preview(
        None, excel=_excel(), mapeo_json="{}", valores_json="{}", campos_json="{}",
        banco_calculado_json=json.dumps({"nombre": "Scotia", "multiplicador": multiplicador}),
        hoja=None, current_user=PERSONA, db=None,
    ))


@pytest.mark.parametrize("multiplicador", ["nan", "NaN", "inf", "-inf", 0, -1, "0", "letras", None])
def test_el_multiplicador_del_banco_tiene_que_ser_un_numero_mayor_que_cero(multiplicador):
    with pytest.raises(HTTPException) as e:
        _preview(multiplicador)
    assert e.value.status_code == 400
    assert "multiplicador" in e.value.detail.lower()


@pytest.mark.parametrize("nombre", ["", "   ", "\t\n"])
def test_un_mapeo_o_un_banco_sin_nombre_no_se_guarda(nombre):
    with pytest.raises(ValidationError):
        conv.MapeoUpsert(nombre=nombre, mapeo={})
    with pytest.raises(ValidationError):
        conv.BancoPresetUpsert(nombre=nombre, multiplicador=0.8)


def test_el_nombre_se_guarda_sin_espacios_y_el_banco_no_acepta_nan():
    assert conv.MapeoUpsert(nombre="  Mundo Hogar ", mapeo={}).nombre == "Mundo Hogar"
    assert conv.BancoPresetUpsert(nombre=" Scotia ", multiplicador=0.8).nombre == "Scotia"
    with pytest.raises(ValidationError):
        conv.BancoPresetUpsert(nombre="Scotia", multiplicador=float("nan"))
    with pytest.raises(ValidationError):
        conv.BancoPresetUpsert(nombre="Scotia", multiplicador=float("inf"))
