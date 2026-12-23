"""Cuándo se lanza el cálculo de la etapa 6 de Clientes VIP (app/services/vip_etapa6/servicio.py), sin base ni procesos:
lo que se pide mientras el cálculo ya corre (guardar la regla durante el cálculo de Selección) no se pierde.

Antes, el segundo pedido devolvía «ya_corre» y se descartaba: el trabajo en curso guardaba lo de la regla vieja (con su
huella vieja) y recién lo relanzaba la revisión de cada hora; mientras tanto Selección quedaba tenue con «Es lo del
último cálculo…» y Datos, en «Calculando», hasta una hora.
"""
from __future__ import annotations

import asyncio

from app.services.vip_etapa6 import servicio


def test_lo_que_se_pide_mientras_corre_se_lanza_al_terminar(monkeypatch):
    monkeypatch.setattr(servicio, "_corriendo", set())
    monkeypatch.setattr(servicio, "_de_nuevo", set())
    llamadas: list[str] = []

    async def lanzar(que, motivo):
        llamadas.append(motivo)
        if len(llamadas) == 1:
            # Mientras corre la primera vuelta, Fidelidad guarda la regla: el segundo pedido llega con el cálculo andando.
            servicio._corriendo.add(que)
            try:
                assert await real(que, "la regla") == "ya_corre"
            finally:
                servicio._corriendo.discard(que)
        return "lista"

    real = servicio.lanzar
    monkeypatch.setattr(servicio, "lanzar", lanzar)
    asyncio.run(servicio._lanzar_sin_romper("seleccion", "carga"))
    # La primera vuelta y otra más, al terminar, con la regla nueva.
    assert llamadas == ["carga", "carga (lo pidieron mientras corría)"]
    assert servicio._de_nuevo == set()


def test_el_pedido_que_llega_mientras_corre_no_se_queda_dando_vueltas(monkeypatch):
    monkeypatch.setattr(servicio, "_corriendo", {"loyalty"})
    monkeypatch.setattr(servicio, "_de_nuevo", set())
    # El que llega con el cálculo andando vuelve enseguida: lo relanza el que está corriendo.
    assert asyncio.run(servicio.lanzar("loyalty", "otra carga")) == "ya_corre"
    assert servicio._de_nuevo == {"loyalty"}
    llamadas: list[str] = []

    async def lanzar(que, motivo):
        llamadas.append(motivo)
        return "ya_corre"

    monkeypatch.setattr(servicio, "lanzar", lanzar)
    asyncio.run(servicio._lanzar_sin_romper("loyalty", "otra carga"))
    assert llamadas == ["otra carga"]


def test_si_cambiaron_los_datos_mientras_se_leian_se_lanza_una_vez_mas(monkeypatch):
    monkeypatch.setattr(servicio, "_corriendo", set())
    monkeypatch.setattr(servicio, "_de_nuevo", set())
    llamadas: list[str] = []

    async def lanzar(que, motivo):
        llamadas.append(motivo)
        return "otra_vez"

    monkeypatch.setattr(servicio, "lanzar", lanzar)
    asyncio.run(servicio._lanzar_sin_romper("seleccion", "carga"))
    assert llamadas == ["carga", "carga (otra vez)"]
