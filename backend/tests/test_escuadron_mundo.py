"""El mundo de la oficina: cada uno decide qué hacer (15/12/2026).

Ivan: «Quiero que ellos dispongan su movimiento… su propio movimiento de NPC
dentro de esa oficina», con los horarios de verdad.

Lo que se fija acá, sin base y sin red:

- lo manda el horario: almuerzan de 13 a 14 en su rincón, duermen de 23 a 7
  y, si trabajan de verdad, están en «trabajo»;
- lo demás lo eligen ellos y nunca dos en el mismo rincón (ni en el de otro);
- con lo mismo, lo mismo (todos ven la misma oficina);
- una entrega trae a alguien a ver y un cartel trae a uno de los técnicos;
- de a dos, los dos saben con quién están;
- un día entero se calcula rápido (corre en el servidor de 1 GB);
- la ruta manda el mundo y la hora, y si el mundo falla la oficina anda igual;
- cada rincón que nombra el servidor existe en el dibujo (frontend).
"""
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import escuadron, escuadron_mundo as em
from app.services.calendario_consultas import URUGUAY

from test_escuadron import ANA, _app, _oficina  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]
CLAVES = tuple(i.clave for i in escuadron.INTEGRANTES)


def uy(dia, hora, minuto=0):
    """Una hora de Montevideo de diciembre de 2026 (el 16 es miércoles)."""
    return datetime(2026, 12, dia, hora, minuto, tzinfo=URUGUAY)


def _dia(desde, horas, reales=None, cada=None):
    """Corre el mundo `horas` desde `desde` y llama a `cada(mundo)` en cada minuto."""
    mundo = em.arrancar(desde, CLAVES)
    reales = reales or {}
    for _ in range(int(horas * 60)):
        em.un_minuto(mundo, reales)
        if cada:
            cada(mundo)
    return mundo


@pytest.fixture(autouse=True)
def _mundo_nuevo():
    em._mundo["actual"] = None
    yield
    em._mundo["actual"] = None


# ---------------------------------------------------------------------------
# El horario manda
# ---------------------------------------------------------------------------

def test_almuerzan_en_su_rincon_de_13_a_14():
    mundo = _dia(uy(16, 11), 2.5)  # hasta las 13:30
    for clave, p in mundo.gente.items():
        assert p.paso.accion == "almorzar", clave
        assert p.paso.rincon == em.CASA[clave]
        assert p.paso.actividad == ("mate" if clave == "clara" else "comiendo")


def _durmiendo(mundo):
    return {c for c, p in mundo.gente.items() if p.paso.accion == "dormir"}


NOCHE = set(em.TURNO_NOCHE)


def test_duermen_segun_su_turno_de_verdad():
    """Ivan (15/12/2026): «se supone que ellos trabajan en la madrugada». Los siete
    del turno de noche trabajan de 2 a 6 de lunes a viernes: nunca duermen en su turno."""
    mundo = _dia(uy(16, 21), 3.5)                  # miércoles 0:30 (madrugada del jueves 17)
    assert _durmiendo(mundo) == set(CLAVES)
    for clave, p in mundo.gente.items():
        assert (p.paso.actividad, p.paso.rincon) == ("durmiendo", em.CAMA[clave])
    for _ in range(int(2.5 * 60)):                 # 3:00: su turno (sin la rutina, despiertos)
        em.un_minuto(mundo, {})
    assert _durmiendo(mundo) == {"valentina"}
    con_la_rutina = {c: em.Real("trabajando") for c in NOCHE}
    em.un_minuto(mundo, con_la_rutina)              # con la rutina corriendo, en su escritorio
    assert {c for c, p in mundo.gente.items() if p.paso.accion == "trabajar"} == NOCHE
    for _ in range(4 * 60):                         # 7:01: el turno terminó y duermen hasta las 8
        em.un_minuto(mundo, {})
    assert _durmiendo(mundo) == NOCHE
    for _ in range(60):                             # 8:01: todos despiertos
        em.un_minuto(mundo, {})
    assert _durmiendo(mundo) == set()


def test_las_noches_sin_turno_duermen_hasta_las_8():
    assert all(em.es_de_dormir(c, uy(19, 3)) for c in CLAVES)          # sábado a las 3
    assert all(em.es_de_dormir(c, uy(19, 7, 30)) for c in NOCHE)
    assert not em.es_de_dormir("valentina", uy(19, 7, 30))
    assert not any(em.es_de_dormir(c, uy(19, 8)) for c in CLAVES)
    assert all(em.es_de_dormir(c, uy(18, 23, 10)) for c in CLAVES)     # a las 23, todos
    assert not any(em.es_de_dormir(c, uy(18, 1, 45)) for c in NOCHE)   # viernes 1:45: ya se levantaron


def test_si_trabaja_de_verdad_esta_en_el_trabajo_y_al_terminar_vuelve():
    trabajando = {"valentina": em.Real("trabajando")}
    mundo = _dia(uy(16, 9), 1, trabajando)
    v = mundo.gente["valentina"]
    assert (v.paso.accion, v.paso.rincon, v.paso.actividad) == ("trabajar", "trabajo", "trabajo")
    assert em.lo_que_ve(mundo, trabajando, mundo.minuto)["valentina"]["que"] == ""  # lo dice lo que avisó
    em.un_minuto(mundo, {})
    assert mundo.gente["valentina"].paso.accion == "descansar"


def test_lo_que_dice_la_lista_es_de_cada_uno():
    mundo = em.arrancar(uy(16, 10), CLAVES)
    vista = em.lo_que_ve(mundo, {}, mundo.minuto)
    assert vista["tomas"]["que"] == "Armando un solitario"
    assert vista["clara"]["que"] == "Con un café junto a la cafetera"


# ---------------------------------------------------------------------------
# Lo eligen ellos
# ---------------------------------------------------------------------------

def test_en_un_dia_nunca_hay_dos_en_el_mismo_rincon_ni_en_el_de_otro():
    choques = []

    def mirar(mundo):
        rincones = [p.paso.rincon for p in mundo.gente.values() if p.paso.rincon != "trabajo"]
        if len(rincones) != len(set(rincones)):
            choques.append((mundo.minuto, rincones))
        for clave, p in mundo.gente.items():
            if p.paso.rincon in {em.CASA[c] for c in CLAVES if c != clave}:
                choques.append((mundo.minuto, clave, p.paso.rincon))

    _dia(uy(16, 7), 24, cada=mirar)
    assert choques == []


def test_hacen_de_todo_y_no_se_quedan_quietos():
    hecho: dict[str, set[str]] = {c: set() for c in CLAVES}
    _dia(uy(16, 7), 16, cada=lambda m: [hecho[c].add(p.paso.accion) for c, p in m.gente.items()])
    todas = set().union(*hecho.values())
    assert {"cafe", "charlar", "cartas", "biblioteca", "pizarron", "ventana", "almorzar"} <= todas
    assert all(len(h) >= 4 for h in hecho.values()), hecho


def test_de_a_dos_los_dos_saben_con_quien():
    vistos = []

    def mirar(mundo):
        for clave, p in mundo.gente.items():
            if p.paso.accion in ("cartas", "charlar"):
                otro = mundo.gente[p.paso.con]
                vistos.append((otro.paso.con == clave, otro.paso.accion == p.paso.accion))

    _dia(uy(16, 7), 12, cada=mirar)
    assert vistos and all(a and b for a, b in vistos)


def test_con_lo_mismo_lo_mismo():
    a = _dia(uy(16, 8), 6)
    b = _dia(uy(16, 8), 6)
    assert {c: p.paso for c, p in a.gente.items()} == {c: p.paso for c, p in b.gente.items()}


def test_un_dia_entero_se_calcula_rapido():
    empieza = time.perf_counter()
    _dia(uy(16, 0), 24)
    assert time.perf_counter() - empieza < 2.0


# ---------------------------------------------------------------------------
# Lo que pasa de verdad trae visitas
# ---------------------------------------------------------------------------

def _visitas(reales, desde=uy(16, 10)):
    quienes = set()

    def mirar(mundo):
        for clave, p in mundo.gente.items():
            if p.paso.accion == "visitar":
                quienes.add((clave, p.paso.rincon))

    _dia(desde, 1, reales, cada=mirar)
    return quienes


def test_una_entrega_trae_a_alguien_a_ver():
    quienes = _visitas({"lucia": em.Real(entrega_en=uy(16, 10, 20))})
    assert quienes
    assert all(r.startswith("visita_lucia_") and c != "lucia" for c, r in quienes)


def test_un_cartel_trae_a_uno_de_los_tecnicos():
    quienes = _visitas({"clara": em.Real(alerta_en=uy(16, 10, 20))})
    assert quienes and all(c in em.TECNICOS for c, _ in quienes)


# ---------------------------------------------------------------------------
# Lo que ve el navegador
# ---------------------------------------------------------------------------

def test_lo_que_ve_trae_de_donde_viene_y_lo_que_sigue_sin_cambiar_el_mundo():
    mundo = _dia(uy(16, 9), 2)
    antes = {c: p.paso for c, p in mundo.gente.items()}
    vista = em.lo_que_ve(mundo, {}, mundo.minuto)
    assert {c: p.paso for c, p in mundo.gente.items()} == antes
    for clave, v in vista.items():
        assert v["pasos"], clave
        for paso in v["pasos"]:
            assert {"desde", "rincon", "actividad", "con", "viene_de"} <= set(paso)
        desdes = [paso["desde"] for paso in v["pasos"]]
        assert desdes == sorted(desdes)


def test_el_mundo_se_pone_al_dia_y_sigue_desde_donde_estaba():
    estados = {c: SimpleNamespace(estado="descansando", entrega=None, alerta=None) for c in CLAVES}
    primero = em.mundo_de_ahora(estados, uy(16, 10))
    assert set(primero) == set(CLAVES)
    mundo = em._mundo["actual"]
    em.mundo_de_ahora(estados, uy(16, 10, 30))
    assert em._mundo["actual"] is mundo and mundo.minuto == uy(16, 10, 30)


def test_si_el_mundo_falla_la_oficina_anda_igual(monkeypatch):
    def roto(*_a, **_k):
        raise RuntimeError("se rompió")

    monkeypatch.setattr(em, "ponerse_al_dia", roto)
    assert em.mundo_de_ahora({}, uy(16, 10)) == {}


def test_la_ruta_manda_el_mundo_de_cada_uno_y_la_hora(monkeypatch):
    datos = _oficina(_app(ANA, monkeypatch))
    assert datos["ahora"]
    for i in datos["integrantes"]:
        assert i["mundo"] and i["mundo"]["pasos"], i["clave"]


def test_cada_rincon_del_servidor_existe_en_el_dibujo():
    ts = (RAIZ / "frontend" / "lib" / "escuadron" / "mundo.ts").read_text(encoding="utf-8")
    fijos = set(re.findall(r"^\s{2}(\w+): (?:sentado|parado)\(", ts, re.M))
    del_dibujo = fijos | {f"visita_{c}_{n}" for c in CLAVES for n in (1, 2)}
    assert "visita_${clave}_${n}" in ts  # los de las visitas se arman así allá
    del_servidor = set(em.CASA.values()) | set(em.CAMA.values()) | {x for par in em.PARES_PARA_CHARLAR for x in par}
    for accion in em.ACCIONES.values():
        del_servidor |= {x for x in accion.lugares if x not in ("casa", "cama")}
    del_servidor |= {em.VISITA[i].format(c) for c in CLAVES for i in (0, 1)}
    assert del_servidor - del_dibujo == set()
    assert set(em.CASA) == set(CLAVES)
