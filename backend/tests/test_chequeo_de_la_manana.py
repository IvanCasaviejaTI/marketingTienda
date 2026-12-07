"""El chequeo diario de las listas corre de mañana (watchlist_service.cuando_chequear).

Ivan, 07/12/2026: los avisos de precio le llegaban a las 6 de la tarde. El
chequeo corría cada 24 h contadas desde el último, así que la hora se iba
corriendo; ahora es uno por día a las 7 de Uruguay, y si a esa hora el
servidor no estaba, corre apenas vuelve.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.services.watchlist_service import cuando_chequear, turno_de

UY = ZoneInfo("America/Montevideo")


def uy(dia: int, hora: int, minuto: int = 0) -> datetime:
    return datetime(2026, 12, dia, hora, minuto, tzinfo=UY)


def test_antes_de_las_7_espera_a_las_7_de_hoy():
    assert cuando_chequear(uy(8, 3, 15), 7, hecho_hoy=False) == uy(8, 7)
    # Aunque el de ayer haya sido a las 6 de la tarde: la hora no se corre.
    assert cuando_chequear(uy(8, 6, 59), 7, hecho_hoy=False) == uy(8, 7)


def test_hecho_el_de_hoy_el_proximo_es_manana_a_las_7():
    assert cuando_chequear(uy(8, 7, 40), 7, hecho_hoy=True) == uy(9, 7)
    assert cuando_chequear(uy(8, 18, 0), 7, hecho_hoy=True) == uy(9, 7)


def test_si_el_de_hoy_no_corrio_corre_ya():
    ahora = uy(8, 11, 20)  # el servidor estuvo caído a las 7
    assert cuando_chequear(ahora, 7, hecho_hoy=False) == ahora


def test_el_turno_es_el_dia_de_uruguay_y_no_el_de_greenwich():
    # 01:30 en Greenwich del 9 son las 22:30 del 8 en Montevideo.
    noche = datetime(2026, 12, 9, 1, 30, tzinfo=timezone.utc)
    assert turno_de(noche, 7) == uy(8, 7)
    assert cuando_chequear(noche, 7, hecho_hoy=True) == uy(9, 7)
