"""El cronograma de los proyectos del Escuadrón (0126; Ivan, 22/12/2026: «tendríamos que armar un cronograma para ver
cómo van los proyectos, cuánto se demora, una línea de tiempo de progreso de cada proyecto que estamos realizando, todo
con seguimiento»).

Lo puro (porcentaje ponderado, atraso, el estado que dicen las tarjetas, el resumen de una línea y quién ve y edita)
va sin base; el circuito (la carga idempotente, el enganche con la pizarra, el historial y los permisos de las
rutas), con una base Postgres (TEST_DATABASE_URL). Los datos son inventados y neutros.
"""
import os
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import escuadron_proyectos as ep

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
HOY = date(2026, 12, 22)


def _etapa(estado, porcentaje=0, peso=1, **extra):
    return {"estado": estado, "porcentaje": porcentaje, "peso": peso, "nombre_corto": None, "titulo": "Una etapa",
            "fin_estimado": None, "fin_real": None, "atraso": {"tipo": "sin_fecha", "dias": 0}, "esperando_a": None,
            **extra}


def _tarjeta(estado, hecha=None, cambio=None, id_=1, en_curso=None, aprobada=None, creada=None):
    return SimpleNamespace(id=id_, estado=estado, decision_hecha_at=hecha, actualizado_at=cambio, en_curso_at=en_curso,
                           aprobado_at=aprobada, creado_at=creada)


def _utc(dia, hora, minuto=0):
    """Una hora de Montevideo (UTC−3) como UTC."""
    return datetime(2026, 12, dia, hora, minuto, tzinfo=timezone.utc) + timedelta(hours=3)


# ---------------------------------------------------------------------------
# Porcentajes
# ---------------------------------------------------------------------------

def test_el_porcentaje_del_proyecto_es_el_de_ivan():
    """4 publicadas y la etapa 4 al 40 % (más dos en fila y una en pausa, que no cuenta): 440/7 = 63 %."""
    etapas = [_etapa("publicada", 100)] * 4 + [_etapa("en_curso", 40), _etapa("en_fila"), _etapa("en_fila"),
                                               _etapa("en_pausa", 50)]
    assert ep.porcentaje_del_proyecto(etapas) == 63
    # Con peso: una etapa de peso 3 al 50 % y una de peso 1 publicada: (150 + 100) / 4 = 62,5 → 63.
    assert ep.porcentaje_del_proyecto([_etapa("en_curso", 50, 3), _etapa("publicada", 100)]) == 63
    assert ep.porcentaje_del_proyecto([]) == 0
    assert ep.porcentaje_del_proyecto([_etapa("en_pausa", 80)]) == 0


def test_el_porcentaje_de_cada_etapa_sigue_su_estado_y_sus_tarjetas():
    assert ep.porcentaje_de("publicada", 10) == 100
    assert ep.porcentaje_de("para_ivan", 40) == 90
    assert ep.porcentaje_de("para_ivan", 95) == 95
    assert ep.porcentaje_de("en_fila", None) == 0
    assert ep.porcentaje_de("en_curso", 40) == 40
    # El 100 es estar publicada.
    assert ep.porcentaje_de("en_curso", 100) == 99
    # Con tres tarjetas y una hecha, nunca menos que un tercio (las descartadas no cuentan).
    assert ep.porcentaje_de("en_curso", 10, hechas=1, vivas=3) == 33
    assert ep.porcentaje_de("en_curso", 80, hechas=1, vivas=3) == 80
    # Una parte de tres que espera a Ivan vale 0,9: 30 %, no 0 (la revisión del 22/12).
    assert ep.porcentaje_de("en_curso", 0, hechas=0, vivas=3, para_ivan=1) == 30
    # El piso de «esperando a Ivan» no se guarda: si vuelve a en curso, vuelve a lo que tenía.
    assert ep.porcentaje_de("en_curso", 40) == 40


# ---------------------------------------------------------------------------
# Atraso, en días corridos y en hora de Montevideo
# ---------------------------------------------------------------------------

def test_el_atraso_en_sus_cuatro_casos():
    d = date
    # Publicada: tarde si se publicó después de lo estimado.
    assert ep.atraso_de("publicada", None, d(2026, 12, 20), d(2026, 12, 18), d(2026, 12, 22), HOY) == {
        "tipo": "tarde", "dias": 2}
    assert ep.atraso_de("publicada", None, d(2026, 12, 23), None, d(2026, 12, 22), HOY)["tipo"] == "a_tiempo"
    # Abierta con el fin estimado pasado: atrasada (frenada: esperando a otros).
    assert ep.atraso_de("en_curso", None, d(2026, 12, 19), d(2026, 12, 15), None, HOY) == {"tipo": "atrasada", "dias": 3}
    assert ep.atraso_de("para_ivan", None, d(2026, 12, 21), None, None, HOY) == {"tipo": "atrasada", "dias": 1}
    assert ep.atraso_de("frenada", None, d(2026, 12, 20), None, None, HOY) == {"tipo": "esperando", "dias": 2}
    # En fila que nunca arrancó y ya pasó su inicio estimado.
    assert ep.atraso_de("en_fila", d(2026, 12, 18), d(2026, 12, 30), None, None, HOY) == {"tipo": "no_arranco", "dias": 4}
    # A tiempo, sin fecha y en pausa.
    assert ep.atraso_de("en_curso", None, d(2026, 12, 23), d(2026, 12, 22), None, HOY)["tipo"] == "a_tiempo"
    assert ep.atraso_de("en_curso", None, None, d(2026, 12, 22), None, HOY) == {"tipo": "sin_fecha", "dias": 0}
    assert ep.atraso_de("en_pausa", None, d(2026, 12, 1), None, None, HOY)["tipo"] == "en_pausa"
    # El fin de semana cuenta: días corridos.
    assert ep.atraso_de("en_curso", None, d(2026, 12, 18), None, None, d(2026, 12, 21))["dias"] == 3


def test_el_dia_es_el_de_montevideo():
    # Las 2:11 del 22/12 en UTC son las 23:11 del 21/12 en Montevideo.
    assert ep.dia_de(datetime(2026, 12, 22, 2, 11, tzinfo=timezone.utc)) == date(2026, 12, 21)
    assert ep.dia_de(datetime(2026, 12, 22, 12, 27, tzinfo=timezone.utc)) == date(2026, 12, 22)
    assert ep.dia_de(None) is None


# ---------------------------------------------------------------------------
# Lo que dicen las tarjetas de la pizarra
# ---------------------------------------------------------------------------

def test_el_estado_que_dicen_las_tarjetas():
    t1 = datetime(2026, 12, 21, 15, 48, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 22, 12, 27, tzinfo=timezone.utc)
    # Todas hechas: publicada, el día (en Montevideo) de la última decisión hecha.
    assert ep.estado_por_tarjetas([_tarjeta("hecho", t1), _tarjeta("hecho", t2)]) == ("publicada", date(2026, 12, 22))
    # Sin decisión, el día del último cambio. Las descartadas no cuentan.
    assert ep.estado_por_tarjetas([_tarjeta("hecho", None, t1), _tarjeta("descartado", None, t2)]) == (
        "publicada", date(2026, 12, 21))
    assert ep.estado_por_tarjetas([_tarjeta("hecho", t1), _tarjeta("en_curso")]) == ("en_curso", None)
    # Esperando a Ivan, solo si todo lo que falta lo espera; si otra parte sigue (o ni arrancó), en curso.
    assert ep.estado_por_tarjetas([_tarjeta("hecho", t1), _tarjeta("para_ivan")]) == ("para_ivan", None)
    assert ep.estado_por_tarjetas([_tarjeta("para_ivan"), _tarjeta("para_ivan")]) == ("para_ivan", None)
    assert ep.estado_por_tarjetas([_tarjeta("aprobado"), _tarjeta("para_ivan")]) == ("en_curso", None)
    assert ep.estado_por_tarjetas([_tarjeta("para_ivan"), _tarjeta("en_curso")]) == ("en_curso", None)
    assert ep.estado_por_tarjetas([_tarjeta("hecho", t1), _tarjeta("aprobado")]) == ("en_curso", None)
    # Anotadas, con el plan listo o aprobadas: no dicen nada.
    assert ep.estado_por_tarjetas([_tarjeta("anotado"), _tarjeta("plan_listo"), _tarjeta("aprobado")]) == (None, None)
    assert ep.estado_por_tarjetas([]) == (None, None)
    # Se descartaron todas (Ivan dijo que no): frenada, esperando que alguien decida cómo sigue.
    d = ep.lo_que_dicen([_tarjeta("descartado", id_=7)])
    assert d.estado == "frenada" and "#7" in d.esperando and "decida" in d.esperando
    # Una descartada y la otra hecha: publicada (lo que quedaba vivo se publicó).
    assert ep.estado_por_tarjetas([_tarjeta("hecho", t1), _tarjeta("descartado")])[0] == "publicada"


def test_el_inicio_que_dicen_las_tarjetas():
    """El inicio real: cuándo pasó a en curso; si nunca pasó, cuándo se aprobó; si tampoco, cuándo se creó. La más
    temprana de las que arrancaron, con de dónde salió (la revisión del 22/12: casi nunca había inicio)."""
    d = ep.lo_que_dicen([_tarjeta("en_curso", id_=14, en_curso=_utc(22, 13, 39), aprobada=_utc(21, 17, 47)),
                         _tarjeta("en_curso", id_=15, en_curso=_utc(22, 14, 0))])
    assert d.estado == "en_curso" and d.inicio == date(2026, 12, 22) and d.inicio_tarjeta == 14
    assert d.inicio_motivo == "La tarjeta #14 pasó a en curso el 22/12 a las 13:39."
    # Saltó de aprobada a esperando a Ivan: desde que se aprobó.
    d = ep.lo_que_dicen([_tarjeta("para_ivan", id_=9, aprobada=_utc(20, 22, 16), creada=_utc(20, 22, 0))])
    assert (d.estado, d.inicio) == ("para_ivan", date(2026, 12, 20)) and "se aprobó el 20/12 a las 22:16" in d.inicio_motivo
    # Creada ya hecha (un informe de la noche): desde que se creó.
    d = ep.lo_que_dicen([_tarjeta("hecho", _utc(22, 9, 59), id_=27, creada=_utc(22, 9, 59))])
    assert (d.estado, d.inicio, d.fin) == ("publicada", date(2026, 12, 22), date(2026, 12, 22))
    assert d.fin_motivo == "La tarjeta #27 se publicó el 22/12 a las 09:59." and "se creó" in d.inicio_motivo
    # Las que no arrancaron no dicen cuándo empezó: no se inventa.
    assert ep.lo_que_dicen([_tarjeta("aprobado", aprobada=_utc(21, 9))]).inicio is None


def test_cuando_las_tarjetas_mueven_la_etapa():
    # Publicada nunca vuelve atrás sola; lo que dicen las tarjetas le gana a lo puesto a mano...
    assert not ep.se_moveria("publicada", "en_curso")
    assert ep.se_moveria("en_fila", "publicada") and ep.se_moveria("para_ivan", "en_curso")
    assert ep.se_moveria("frenada", "en_curso") and ep.se_moveria("en_pausa", "en_curso")
    # ...salvo al ponerse al día al arrancar: una frenada o en pausa a mano solo se mueve si se publicó.
    assert not ep.se_moveria("frenada", "en_curso", respetar_lo_manual=True)
    assert not ep.se_moveria("en_pausa", "frenada", respetar_lo_manual=True)
    assert ep.se_moveria("frenada", "publicada", respetar_lo_manual=True)
    assert not ep.se_moveria("en_curso", None) and not ep.se_moveria("en_curso", "en_curso")


def test_lo_que_espera_a_ivan():
    """Cada tarjeta que espera a Ivan, aunque otras partes de la etapa sigan en curso; nada de lo descartado ni de lo
    publicado; y una etapa puesta a mano en «esperando a Ivan», con su PR (la revisión del 22/12)."""
    pr = "https://github.com/IvanCasaviejaTI/marketingTienda/pull/"

    def etapa(id_, estado, tarjetas, prs=()):
        return {"id": id_, "estado": estado, "nombre_corto": f"Etapa {id_}", "titulo": "x", "prs": list(prs),
                "tarjetas": [{"id": i, "titulo": f"Tarjeta {i}", "estado": e, "pr": p} for i, e, p in tarjetas]}

    proyectos = [{"id": 1, "titulo": "Clientes VIP: el pedido", "archivado": False, "etapas": [
        etapa(6, "en_curso", [(14, "en_curso", None), (15, "para_ivan", pr + "1"), (16, "en_curso", None)]),
        etapa(7, "frenada", [(20, "descartado", pr + "2")]),
        etapa(8, "para_ivan", [], prs=[pr + "3"]),
        etapa(9, "publicada", [(21, "para_ivan", pr + "4")]),
    ]}, {"id": 2, "titulo": "Archivado", "archivado": True, "etapas": [etapa(10, "para_ivan", [(22, "para_ivan", None)])]}]
    lista = ep.esperando_a_ivan(proyectos)
    assert [(x["etapa_id"], x["tarjeta_id"], x["parte"], x["pr"]) for x in lista] == [
        (6, 15, True, pr + "1"), (8, None, False, pr + "3")]


# ---------------------------------------------------------------------------
# El resumen de una línea
# ---------------------------------------------------------------------------

def test_el_resumen_de_una_linea():
    etapas = [_etapa("publicada", 100)] * 4 + [
        _etapa("en_curso", 40, nombre_corto="Etapa 4", fin_estimado=date(2026, 12, 23),
               atraso={"tipo": "a_tiempo", "dias": 0}),
        _etapa("en_fila", nombre_corto="Etapa 5"), _etapa("en_fila", nombre_corto="Etapa 6"),
        _etapa("en_pausa", nombre_corto="Promociones")]
    assert ep.resumen_de("Clientes VIP: el pedido del área", etapas) == (
        "Clientes VIP: 4 de 7 etapas publicadas, 63%, la etapa 4 en curso, se estima 23/12.")
    # Sin fecha estimada no se inventa; un nombre que no es «Etapa N» va entre comillas.
    otra = [_etapa("publicada", 100), _etapa("para_ivan", 90, nombre_corto="Pizarra nueva")]
    assert ep.resumen_de("El Escuadrón", otra) == (
        "El Escuadrón: 1 de 2 etapas publicadas, 95%, «Pizarra nueva» espera a Ivan, sin fecha estimada.")
    # Frenada: qué espera. Atrasada: cuántos días.
    frenada = [_etapa("publicada", 100), _etapa("frenada", nombre_corto="Cruce", esperando_a="la tabla de equivalencias",
                                                atraso={"tipo": "esperando", "dias": 2})]
    assert ep.resumen_de("Otro proyecto", frenada) == (
        "Otro proyecto: 1 de 2 etapas publicadas, 50%, «Cruce» frenada: espera la tabla de equivalencias, "
        "atrasada 2 días.")
    # Lo que sigue en fila.
    assert ep.resumen_de("Uno", [_etapa("publicada", 100), _etapa("en_fila", nombre_corto="Etapa 2")]) == (
        "Uno: 1 de 2 etapas publicadas, 50%, sigue la etapa 2, sin fecha estimada.")
    # Terminado, y sin etapas.
    fin = [_etapa("publicada", 100, fin_real=date(2026, 12, 21)), _etapa("publicada", 100, fin_real=date(2026, 12, 22))]
    assert ep.resumen_de("Listo", fin) == "Listo: terminado el 22/12 (2 de 2)."
    assert ep.resumen_de("Vacío", []) == "Vacío: sin etapas cargadas todavía."
    assert ep.estado_del_proyecto(fin) == "terminado"
    assert ep.estado_del_proyecto(etapas) == "en_curso"
    assert ep.estado_del_proyecto(frenada) == "frenado"


def test_el_resumen_dice_lo_atrasado_y_lo_que_espera_a_ivan_aunque_no_sea_lo_nombrado():
    """La revisión del 22/12: el resumen nombraba solo la primera etapa en curso; otra atrasada o una parte que espera
    a Ivan no se veían sin bajar."""
    etapas = [_etapa("publicada", 100, nombre_corto="Etapa 1"),
              _etapa("en_curso", 20, nombre_corto="Etapa 5", partes_para_ivan=0),
              _etapa("en_curso", 30, nombre_corto="Etapa 6", partes_para_ivan=1, fin_estimado=date(2026, 12, 20),
                     atraso={"tipo": "atrasada", "dias": 2}),
              _etapa("para_ivan", 90, nombre_corto="En herramientas")]
    assert ep.resumen_de("Clientes VIP: el pedido", etapas) == (
        "Clientes VIP: 1 de 4 etapas publicadas, 60%, la etapa 5 en curso, sin fecha estimada; "
        "atrasada la etapa 6 (2 días); espera a Ivan la etapa 6 y «En herramientas».")
    # Una parte de la nombrada que espera a Ivan.
    una = [_etapa("en_curso", 30, nombre_corto="Etapa 6", partes_para_ivan=1)]
    assert ep.resumen_de("Clientes VIP", una) == (
        "Clientes VIP: 0 de 1 etapas publicadas, 30%, la etapa 6 en curso (1 parte espera a Ivan), sin fecha estimada.")


# ---------------------------------------------------------------------------
# Quién ve y quién edita
# ---------------------------------------------------------------------------

def _u(*permisos, superusuario=False, externo=False, clave_fija=False, id_=1):
    return SimpleNamespace(id=id_, permissions=list(permisos), is_superuser=superusuario, es_externo=externo,
                           clave_fija=clave_fija, full_name="Alguien", mundos=["tienda_inglesa"],
                           calendario_alcance="todo", is_active=True, empresa=None)


def test_quien_ve_y_quien_edita():
    equipo = _u("escuadron.oficina", "calendario.view")
    ivan = _u("escuadron.oficina", superusuario=True)
    admin = _u("platform.admin")
    agente = _u("escuadron.contar", clave_fija=True)
    agencia = _u("calendario.view", "escuadron.oficina", externo=True)
    local = _u("escuadron.oficina", "redexpres.mi_pedido")
    pide = _u("escuadron.pedir", "calendario.view")
    for u in (equipo, ivan, admin, agente):
        assert ep.puede_ver(u)
    for u in (agencia, local, pide, None):
        assert not ep.puede_ver(u)
    assert ep.puede_editar(ivan) and ep.puede_editar(admin) and ep.puede_editar(agente)
    assert not ep.puede_editar(equipo) and not ep.puede_editar(pide) and not ep.puede_editar(agencia)
    # escuadron.contar sin la clave fija (una persona) no es la cuenta de agente.
    assert not ep.puede_editar(_u("escuadron.contar", "calendario.view"))


def _app(monkeypatch, usuario):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron_proyectos as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    async def base():
        yield SimpleNamespace()

    async def leer(_db, _u, archivados=False):
        return {"hoy": "2026-12-22", "puede_editar": False, "esperando_a_ivan": [], "proyectos": []}

    monkeypatch.setattr(rutas.ep, "leer", leer)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: usuario
    return TestClient(app), rutas.router.prefix


def test_las_rutas_cuidan_quien_ve_y_quien_edita(monkeypatch):
    c, pre = _app(monkeypatch, _u("escuadron.oficina", "calendario.view"))
    assert c.get(pre).status_code == 200
    # Del equipo pero sin ser admin: lee, no edita.
    r = c.post(pre, json={"clave": "uno", "titulo": "Uno"})
    assert r.status_code == 403 and "Ivan" in r.json()["detail"]
    for u in (_u("calendario.view", "escuadron.oficina", externo=True), _u("escuadron.pedir", "calendario.view"),
              _u("escuadron.oficina", "redexpres.mi_pedido")):
        c, pre = _app(monkeypatch, u)
        assert c.get(pre).status_code == 403
        assert c.get(f"{pre}/etapas/1").status_code == 403
    # Un id que la base no puede tener no llega a la base.
    c, pre = _app(monkeypatch, _u("escuadron.oficina", superusuario=True))
    assert c.get(f"{pre}/etapas/3000000000").status_code == 422
    # El PR es un link de GitHub; la clave, corta y sin espacios.
    assert c.patch(f"{pre}/etapas/1", json={"pr": "https://otro.sitio/x"}).status_code == 422
    assert c.post(pre, json={"clave": "Con Espacios", "titulo": "Uno"}).status_code == 422


# ---------------------------------------------------------------------------
# El circuito, con base
# ---------------------------------------------------------------------------

if URL:
    from sqlalchemy import select, text

    from app.models.pizarra_escuadron import PizarraEscuadron
    from app.models.proyecto_escuadron import ProyectoHistorial
    from app.models.user import User
    from app.services import escuadron_pizarra
    from test_tablero_agencia_api import Cliente, _persona, correr

    PR = "https://github.com/IvanCasaviejaTI/marketingTienda/pull/"


async def _gente(d):
    """Ivan (superadmin), alguien del equipo con la oficina, la cuenta de agente, una agencia y quien solo pide."""
    ivan_u = await _persona(d, "Ivan Cronograma", permisos=("escuadron.oficina", "calendario.view"))
    agente_u = await _persona(d, "Agente Cronograma", permisos=("escuadron.contar",))
    async with d.Sesion() as s:
        (await s.get(User, ivan_u.id)).is_superuser = True
        (await s.get(User, agente_u.id)).clave_fija = True
        await s.commit()
    return SimpleNamespace(
        ivan=Cliente(d.http, ivan_u), ivan_u=ivan_u, agente=Cliente(d.http, agente_u),
        equipo=Cliente(d.http, await _persona(d, "Equipo Mira", permisos=("escuadron.oficina", "calendario.view"))),
        agencia=Cliente(d.http, await _persona(d, "Agencia Mira", permisos=("calendario.view",), externo=True,
                                               empresa=f"Agencia {d.sufijo}")),
        pide=Cliente(d.http, await _persona(d, "Solo Pide", permisos=("escuadron.pedir", "calendario.view"))))


async def _tarjeta_en_la_pizarra(d, titulo, estado="aprobado", hecha=None, pr=""):
    async with d.Sesion() as s:
        f = await escuadron_pizarra.anotar(s, "plan", titulo, "", None, "anotado")
        f.estado = estado
        f.pr = pr
        if hecha is not None:
            f.decision, f.decision_at, f.decision_hecha_at = "a_produccion", hecha, hecha
        await s.commit()
        return f.id


def _proyecto(datos, clave):
    return next(p for p in datos["proyectos"] if p["clave"] == clave)


def _etapa_de(proyecto, clave):
    return next(e for e in proyecto["etapas"] if e["clave"] == clave)


@_con_base
def test_cargar_es_idempotente_y_en_seco_no_guarda_nada():
    async def prueba(d):
        g = await _gente(d)
        hecha = datetime(2026, 12, 21, 15, 48, tzinfo=timezone.utc)   # 12:48 en Montevideo
        t_hecha = await _tarjeta_en_la_pizarra(d, "Etapa uno, publicada", "hecho", hecha, PR + "900")
        t_aprobada = await _tarjeta_en_la_pizarra(d, "Etapa dos, aprobada")
        clave = f"proyecto-{d.sufijo}"
        carga = {"proyectos": [{
            "clave": clave, "titulo": "Un proyecto de prueba: el pedido del área", "detalle": "Para probar.",
            "etapas": [
                {"clave": "etapa-1", "titulo": "La primera", "nombre_corto": "Etapa 1", "inicio_real": "2026-12-21",
                 "tarjetas": [t_hecha]},
                {"clave": "etapa-2", "titulo": "La segunda", "nombre_corto": "Etapa 2", "estado": "en_curso",
                 "inicio_real": "2026-12-22", "porcentaje": 40, "tarjetas": [t_aprobada]},
                {"clave": "etapa-3", "titulo": "La tercera", "nombre_corto": "Etapa 3"},
                {"clave": "pausa", "titulo": "Lo que quedó en pausa", "estado": "en_pausa"},
                {"clave": "frenada", "titulo": "Espera a otros", "estado": "frenada", "inicio_real": "2026-12-22",
                 "esperando_a": "la tabla de equivalencias de otra área"},
            ]}], "origen": "precarga"}

        # En seco: dice qué cambiaría y no guarda nada.
        r = await g.agente.post("/escuadron/proyectos/cargar", json={**carga, "en_seco": True})
        assert r.status_code == 200, r.text
        assert r.json()["en_seco"] and r.json()["cambios"]
        assert {c["campo"] for c in r.json()["cambios"]} >= {"creado", "creada", "estado", "fin_real", "tarjetas"}
        assert all(p["clave"] != clave for p in (await g.ivan.get("/escuadron/proyectos")).json()["proyectos"])

        # En firme.
        r = await g.agente.post("/escuadron/proyectos/cargar", json=carga)
        assert r.status_code == 200, r.text
        primera = len(r.json()["cambios"])
        datos = (await g.equipo.get("/escuadron/proyectos")).json()
        p = _proyecto(datos, clave)
        e1 = _etapa_de(p, "etapa-1")
        # La tarjeta hecha publica la etapa con el día de la decisión (en Montevideo); el inicio, el que se cargó.
        assert e1["estado"] == "publicada" and e1["fin_real"] == "2026-12-21" and e1["inicio_real"] == "2026-12-21"
        assert e1["prs"] == [PR + "900"] and e1["tarjetas"][0]["id"] == t_hecha
        e2 = _etapa_de(p, "etapa-2")
        assert e2["estado"] == "en_curso" and e2["porcentaje"] == 40 and e2["inicio_real"] == "2026-12-22"
        assert _etapa_de(p, "frenada")["esperando_a"].startswith("la tabla")
        # 1 publicada de 4 que cuentan (la pausa no): (100 + 40) / 4 = 35.
        assert (p["publicadas"], p["total"], p["porcentaje"]) == (1, 4, 35)
        assert p["resumen"] == "Un proyecto de prueba: 1 de 4 etapas publicadas, 35%, la etapa 2 en curso, sin fecha estimada."
        assert p["estado"] == "en_curso" and p["inicio"] == "2026-12-21"
        assert datos["puede_editar"] is False
        assert primera > 5

        # Otra vez lo mismo: nada nuevo (ni proyecto ni etapas duplicadas, ni historial).
        r = await g.agente.post("/escuadron/proyectos/cargar", json=carga)
        assert r.status_code == 200, r.text
        assert [c for c in r.json()["cambios"] if c["campo"] != "titulo"] == []
        p2 = _proyecto((await g.equipo.get("/escuadron/proyectos")).json(), clave)
        assert [e["id"] for e in p2["etapas"]] == [e["id"] for e in p["etapas"]]
        # Lo que viene null no se toca: una carga sin fechas no borra las que había.
        r = await g.agente.post("/escuadron/proyectos/cargar", json={"proyectos": [{
            "clave": clave, "titulo": "Un proyecto de prueba: el pedido del área",
            "etapas": [{"clave": "etapa-2", "titulo": "La segunda", "fin_estimado": "2026-12-23"}]}]})
        assert r.status_code == 200, r.text
        e2 = _etapa_de(_proyecto((await g.ivan.get("/escuadron/proyectos")).json(), clave), "etapa-2")
        assert e2["inicio_real"] == "2026-12-22" and e2["fin_estimado"] == "2026-12-23" and e2["porcentaje"] == 40
        # La historia la ve el equipo, con quién hizo cada cosa.
        r = await g.equipo.get(f"/escuadron/proyectos/etapas/{e2['id']}")
        assert r.status_code == 200, r.text
        historia = r.json()["historial"]
        assert {h["origen"] for h in historia} == {"precarga", "rutina"}
        assert {h["campo"] for h in historia} >= {"creada", "estado", "porcentaje", "inicio_real", "tarjetas", "fin_estimado"}
        assert all(h["quien"] == "Agente Cronograma" for h in historia)
        # Una carga con una tarjeta que no existe: 422, y no queda nada a medias.
        r = await g.agente.post("/escuadron/proyectos/cargar", json={"proyectos": [{
            "clave": f"otro-{d.sufijo}", "titulo": "Otro", "etapas": [{"clave": "e", "titulo": "Una", "tarjetas": [999_999]}]}]})
        assert r.status_code == 422 and "#999999" in r.json()["detail"]
        assert all(x["clave"] != f"otro-{d.sufijo}" for x in (await g.ivan.get("/escuadron/proyectos")).json()["proyectos"])
    correr(prueba)


@_con_base
def test_la_pizarra_mueve_la_etapa_sola_y_queda_en_el_historial(monkeypatch):
    async def prueba(d):
        g = await _gente(d)
        monkeypatch.setattr(escuadron_pizarra.settings, "QUIEN_PUBLICA_ID", g.ivan_u.id)
        sola = await _tarjeta_en_la_pizarra(d, "Una etapa sola")
        tres = [await _tarjeta_en_la_pizarra(d, f"Parte {n} de 3") for n in (1, 2, 3)]
        r = await g.ivan.post("/escuadron/proyectos", json={"clave": f"mover-{d.sufijo}", "titulo": "Se mueve solo"})
        assert r.status_code == 201, r.text
        pid = r.json()["id"]
        r = await g.ivan.post(f"/escuadron/proyectos/{pid}/etapas", json={
            "clave": "sola", "titulo": "La etapa sola", "nombre_corto": "Etapa 1", "tarjetas": [sola],
            "inicio_estimado": "2026-12-20", "fin_estimado": "2026-12-23"})
        assert r.status_code == 201, r.text
        sola_id = r.json()["etapa"]["id"]
        assert r.json()["etapa"]["estado"] == "en_fila"
        r = await g.ivan.post(f"/escuadron/proyectos/{pid}/etapas", json={
            "clave": "en-tres", "titulo": "La etapa en tres partes", "tarjetas": tres})
        tres_id = r.json()["etapa"]["id"]

        async def etapa(eid):
            r = await g.ivan.get(f"/escuadron/proyectos/etapas/{eid}")
            assert r.status_code == 200, r.text
            return r.json()

        # La tarjeta pasa a en curso: la etapa también, con el inicio real de hoy.
        r = await g.agente.patch(f"/escuadron/pizarra/{sola}", json={"estado": "en_curso"})
        assert r.status_code == 200, r.text
        e = await etapa(sola_id)
        hoy = ep.dia_de(datetime.now(timezone.utc)).isoformat()
        assert e["etapa"]["estado"] == "en_curso" and e["etapa"]["inicio_real"] == hoy
        # Esperando a Ivan, con su PR: 90 % y aparece en lo que espera a Ivan.
        r = await g.agente.patch(f"/escuadron/pizarra/{sola}", json={"estado": "para_ivan", "pr": PR + "901"})
        assert r.status_code == 200, r.text
        e = await etapa(sola_id)
        assert e["etapa"]["estado"] == "para_ivan" and e["etapa"]["porcentaje"] == 90 and e["etapa"]["prs"] == [PR + "901"]
        lista = (await g.ivan.get("/escuadron/proyectos")).json()["esperando_a_ivan"]
        assert {"etapa_id": sola_id, "tarjeta_id": sola, "pr": PR + "901"}.items() <= next(
            x for x in lista if x["etapa_id"] == sola_id).items()
        # Ivan la manda a rehacer: vuelve a en curso (se mueve en las dos direcciones).
        assert (await g.agente.patch(f"/escuadron/pizarra/{sola}", json={"estado": "en_curso"})).status_code == 200
        assert (await etapa(sola_id))["etapa"]["estado"] == "en_curso"
        assert (await g.agente.patch(f"/escuadron/pizarra/{sola}", json={"estado": "para_ivan"})).status_code == 200
        # Ivan decide y el publicador la marca hecha: publicada hoy, al 100 %.
        r = await g.ivan.post(f"/escuadron/pizarra/{sola}/decision", json={"decision": "a_produccion"})
        assert r.status_code == 200, r.text
        r = await g.agente.patch(f"/escuadron/pizarra/{sola}", json={
            "decision_resultado": "hecha", "estado": "hecho", "decision_nota": "Publicado.",
            "decision_at": r.json()["decision_at"]})
        assert r.status_code == 200, r.text
        e = await etapa(sola_id)
        assert e["etapa"]["estado"] == "publicada" and e["etapa"]["fin_real"] == hoy and e["etapa"]["porcentaje"] == 100
        # El historial: cuándo arrancó, cada paso y cuándo se publicó, todo desde la pizarra y con la tarjeta.
        desde_la_pizarra = [h for h in e["historial"] if h["origen"] == "pizarra"]
        assert [(h["campo"], h["despues"]) for h in reversed(desde_la_pizarra) if h["campo"] == "estado"] == [
            ("estado", "en_curso"), ("estado", "para_ivan"), ("estado", "en_curso"), ("estado", "para_ivan"),
            ("estado", "publicada")]
        assert {h["campo"] for h in desde_la_pizarra} >= {"estado", "inicio_real", "fin_real"}
        assert all(h["tarjeta_id"] == sola for h in desde_la_pizarra)
        # El inicio real dice de dónde salió: cuándo la tarjeta pasó a en curso.
        assert f"La tarjeta #{sola} pasó a en curso" in next(h["motivo"] for h in desde_la_pizarra
                                                            if h["campo"] == "inicio_real")
        # Publicada no vuelve atrás sola, aunque la tarjeta vuelva a moverse.
        assert (await g.agente.patch(f"/escuadron/pizarra/{sola}", json={"estado": "en_curso"})).status_code == 200
        assert (await etapa(sola_id))["etapa"]["estado"] == "publicada"

        # La etapa de tres tarjetas: se publica recién con la tercera.
        for n, t in enumerate(tres, start=1):
            assert (await g.agente.patch(f"/escuadron/pizarra/{t}", json={"estado": "hecho"})).status_code == 200
            e = (await etapa(tres_id))["etapa"]
            if n < 3:
                assert e["estado"] == "en_curso" and e["porcentaje"] == round(100 * n / 3), (n, e)
            else:
                assert e["estado"] == "publicada" and e["porcentaje"] == 100
        # Si se descartan todas sus tarjetas, la etapa queda frenada: alguien decide cómo sigue (no «en curso» para
        # siempre).
        otra = await _tarjeta_en_la_pizarra(d, "Una que se descarta")
        r = await g.ivan.post(f"/escuadron/proyectos/{pid}/etapas", json={
            "clave": "descartada", "titulo": "Con una tarjeta descartada", "estado": "en_curso", "tarjetas": [otra]})
        did = r.json()["etapa"]["id"]
        assert r.json()["etapa"]["estado"] == "en_curso"
        assert (await g.agente.patch(f"/escuadron/pizarra/{otra}", json={"estado": "descartado"})).status_code == 200
        e = await etapa(did)
        assert e["etapa"]["estado"] == "frenada" and f"#{otra}" in e["etapa"]["esperando_a"]
        assert any(h["campo"] == "tarjetas" and "descartada" in h["motivo"] for h in e["historial"])
    correr(prueba)


@_con_base
def test_reprogramar_pide_motivo_y_los_permisos_de_cada_uno():
    async def prueba(d):
        g = await _gente(d)
        r = await g.ivan.post("/escuadron/proyectos", json={"clave": f"fechas-{d.sufijo}", "titulo": "Con fechas"})
        pid = r.json()["id"]
        r = await g.ivan.post(f"/escuadron/proyectos/{pid}/etapas", json={"clave": "una", "titulo": "Una etapa"})
        eid = r.json()["etapa"]["id"]
        ruta = f"/escuadron/proyectos/etapas/{eid}"
        # La primera estimación no pide motivo.
        r = await g.ivan.patch(ruta, json={"inicio_estimado": "2026-12-22", "fin_estimado": "2026-12-23"})
        assert r.status_code == 200, r.text
        # Correrla, sí.
        r = await g.ivan.patch(ruta, json={"fin_estimado": "2026-12-26"})
        assert r.status_code == 422 and "por qué se reprograma" in r.json()["detail"]
        r = await g.ivan.patch(ruta, json={"fin_estimado": "2026-12-26", "motivo": "Esperamos la revisión de otra área"})
        assert r.status_code == 200, r.text
        repro = next(h for h in r.json()["historial"] if h["campo"] == "fin_estimado" and h["antes"])
        assert (repro["antes"], repro["despues"], repro["motivo"], repro["origen"]) == (
            "2026-12-23", "2026-12-26", "Esperamos la revisión de otra área", "persona")
        # Fechas al revés, frenada sin decir qué espera: 422.
        assert (await g.ivan.patch(ruta, json={"inicio_estimado": "2026-12-28", "motivo": "x"})).status_code == 422
        r = await g.ivan.patch(ruta, json={"estado": "frenada"})
        assert r.status_code == 422 and "espera" in r.json()["detail"]
        r = await g.ivan.patch(ruta, json={"estado": "frenada", "esperando_a": "otra área"})
        assert r.status_code == 200 and r.json()["etapa"]["esperando_a"] == "otra área"
        # Publicada a mano, con su fin real; volver atrás pisa una fecha real: pide motivo.
        r = await g.ivan.patch(ruta, json={"estado": "publicada", "fin_real": "2026-12-22"})
        assert r.status_code == 200 and r.json()["etapa"]["porcentaje"] == 100
        assert (await g.ivan.patch(ruta, json={"estado": "en_curso"})).status_code == 422
        r = await g.ivan.patch(ruta, json={"estado": "en_curso", "motivo": "Se encontró un error después de publicar"})
        assert r.status_code == 200 and r.json()["etapa"]["fin_real"] is None
        # Lo que no existe.
        assert (await g.ivan.patch("/escuadron/proyectos/etapas/999999", json={"porcentaje": 3})).status_code == 404
        assert (await g.ivan.put(f"{ruta}/tarjetas", json={"tarjetas": [999_999]})).status_code == 422
        assert (await g.ivan.post("/escuadron/proyectos", json={"clave": f"fechas-{d.sufijo}", "titulo": "Otra vez"})
                ).status_code == 409
        # Quién: el equipo lee y no edita; la agencia y quien solo pide no ven nada.
        assert (await g.equipo.get("/escuadron/proyectos")).status_code == 200
        assert (await g.equipo.patch(ruta, json={"porcentaje": 50})).status_code == 403
        for c in (g.agencia, g.pide):
            assert (await c.get("/escuadron/proyectos")).status_code == 403
            assert (await c.get(ruta)).status_code == 403
            assert (await c.post("/escuadron/proyectos/cargar", json={"proyectos": []})).status_code == 403
        # Archivar: deja de verse (salvo pidiéndolo).
        assert (await g.ivan.patch(f"/escuadron/proyectos/{pid}", json={"archivado": True})).status_code == 200
        assert all(p["id"] != pid for p in (await g.ivan.get("/escuadron/proyectos")).json()["proyectos"])
        assert any(p["id"] == pid for p in (await g.ivan.get("/escuadron/proyectos", params={"archivados": True})
                                            ).json()["proyectos"])
    correr(prueba)


@_con_base
def test_si_el_cronograma_falla_la_pizarra_sigue_igual(monkeypatch, caplog):
    """El enganche corre en un savepoint: un error de la base adentro del cronograma se deshace solo y el PATCH de la
    pizarra (el del publicador también) da 200, con su cambio guardado."""
    async def prueba(d):
        g = await _gente(d)
        t = await _tarjeta_en_la_pizarra(d, "Una tarjeta enganchada")
        r = await g.ivan.post("/escuadron/proyectos", json={"clave": f"falla-{d.sufijo}", "titulo": "Falla"})
        r = await g.ivan.post(f"/escuadron/proyectos/{r.json()['id']}/etapas", json={
            "clave": "una", "titulo": "Una", "tarjetas": [t]})
        eid = r.json()["etapa"]["id"]

        async def roto(db, tarjeta, antes):
            await db.execute(text("SELECT * FROM una_tabla_que_no_existe"))

        original = ep._por_la_tarjeta
        monkeypatch.setattr(ep, "_por_la_tarjeta", roto)
        r = await g.agente.patch(f"/escuadron/pizarra/{t}", json={"estado": "en_curso"})
        assert r.status_code == 200, r.text
        assert r.json()["estado"] == "en_curso"
        async with d.Sesion() as s:
            assert (await s.get(PizarraEscuadron, t)).estado == "en_curso"
        assert (await g.ivan.get(f"/escuadron/proyectos/etapas/{eid}")).json()["etapa"]["estado"] == "en_fila"
        assert "cronograma" in caplog.text
        # Con el cronograma andando de nuevo, el próximo cambio la mueve.
        monkeypatch.setattr(ep, "_por_la_tarjeta", original)
        assert (await g.agente.patch(f"/escuadron/pizarra/{t}", json={"estado": "para_ivan"})).status_code == 200
        assert (await g.ivan.get(f"/escuadron/proyectos/etapas/{eid}")).json()["etapa"]["estado"] == "para_ivan"
        async with d.Sesion() as s:
            filas = (await s.execute(select(ProyectoHistorial).where(ProyectoHistorial.etapa_id == eid))).scalars().all()
            assert any(h.campo == "estado" and h.despues == "para_ivan" and h.origen == "pizarra" for h in filas)
    correr(prueba)


# ---------------------------------------------------------------------------
# Lo que encontró la revisión del 22/12/2026
# ---------------------------------------------------------------------------

async def _con_la_tarjeta(d, tarjeta_id, **campos):
    """Le cambia columnas a una tarjeta sin pasar por la pizarra (sin el enganche): fechas de antes, o un cambio que
    el enganche se perdió."""
    async with d.Sesion() as s:
        f = await s.get(PizarraEscuadron, tarjeta_id)
        for k, v in campos.items():
            setattr(f, k, v)
        await s.commit()


def _migracion_0128():
    import importlib.util
    from pathlib import Path

    ruta = Path(__file__).resolve().parent.parent / "migrations" / "versions" / "0128_precarga_de_proyectos.py"
    spec = importlib.util.spec_from_file_location("precarga_0128", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _mvd(dia, hora, minuto=0):
    return datetime(2026, 12, dia, hora, minuto, tzinfo=timezone.utc) + timedelta(hours=3)


@_con_base
def test_la_precarga_entra_una_vez_y_los_estados_salen_de_la_pizarra():
    """La 0128 carga los proyectos de hoy y el servidor, al arrancar, les pone el estado y el fin real de sus
    tarjetas. Con los estados y las fechas de producción del 22/12 (la etapa 4 ya publicada, la 5 y la 6 en curso):
    ningún paso inventado en el historial, los PR que son de cada una y se puede correr de nuevo sin nada nuevo."""
    async def prueba(d):
        g = await _gente(d)
        m = _migracion_0128()
        # Las tarjetas, con el título con que empiezan las de producción, su estado y su PR (22/12, 18:30).
        estados = {8: ("hecho", _mvd(21, 12, 48)), 18: ("hecho", _mvd(21, 19, 45)), 11: ("hecho", _mvd(22, 2, 11)),
                   12: ("hecho", _mvd(22, 9, 27)), 13: ("hecho", _mvd(22, 13, 18)), 19: ("en_curso", None),
                   14: ("en_curso", None), 15: ("en_curso", None), 16: ("en_curso", None), 35: ("en_curso", None),
                   17: ("anotado", None), 24: ("hecho", _mvd(21, 20, 35)), 23: ("hecho", _mvd(21, 19, 53)),
                   34: ("hecho", _mvd(22, 13, 26)), 36: ("hecho", _mvd(22, 13, 52)), 37: ("en_curso", None),
                   39: ("en_curso", None), 20: ("hecho", _mvd(22, 18, 28)), 40: ("hecho", _mvd(22, 15, 59)),
                   38: ("en_curso", None)}
        prs = {8: 227, 18: 239, 11: 242, 12: 243, 13: 250, 24: 241, 23: 240, 34: 249, 36: 251, 39: 252, 20: 253,
               40: 255}
        empiezan = {n: empieza for p in m.PROYECTOS for e in p["etapas"] for n, empieza in e.get("tarjetas", [])}
        assert set(empiezan) == set(estados)
        ids = {}
        for n, (estado, hecha) in estados.items():
            pr = PR + str(prs[n]) if n in prs else ""
            ids[n] = await _tarjeta_en_la_pizarra(d, f"{empiezan[n]}: prueba", estado, hecha, pr)

        async def precargar(mapa):
            async with d.Sesion() as s:
                r = await s.run_sync(lambda ss: m.precargar(ss.connection(), ids=mapa))
                await s.commit()
                return r

        # Si la #13 no es la etapa 4 de Clientes VIP (otra base), no carga nada.
        assert (await precargar({**ids, 13: ids[8]}))["cargado"] is False
        r = await precargar(ids)
        assert r == {"cargado": True, "proyectos": ["clientes-vip", "escuadron-soporte", "max-marketing-cloud"],
                     "sin_enganchar": []}
        async with d.Sesion() as s:
            assert await ep.sincronizar(s) > 0
            await s.commit()
        datos = (await g.ivan.get("/escuadron/proyectos")).json()
        vip, soporte, mc = (_proyecto(datos, c) for c in ("clientes-vip", "escuadron-soporte", "max-marketing-cloud"))

        def como(p, clave):
            e = _etapa_de(p, clave)
            return e["estado"], e["inicio_real"], e["fin_real"]

        assert como(vip, "etapa-1") == ("publicada", "2026-12-21", "2026-12-21")
        assert como(vip, "etapa-4") == ("publicada", "2026-12-22", "2026-12-22")
        assert como(vip, "etapa-5") == ("en_curso", "2026-12-22", None)
        assert como(vip, "etapa-6") == ("en_curso", "2026-12-22", None)
        assert como(vip, "promociones")[0] == "en_pausa"
        assert (vip["publicadas"], vip["total"]) == (5, 8)
        # «Probar toda la app» es la #37 (su PR, el #254, lo trae la etapa); el #252 es de «Un Escuadrón proactivo».
        probar = _etapa_de(soporte, "probar-toda-la-app")
        assert [t["id"] for t in probar["tarjetas"]] == [ids[37]] and probar["prs"] == [PR + "254"]
        assert _etapa_de(soporte, "escuadron-proactivo")["prs"] == [PR + "252"]
        assert como(soporte, "pizarra-nueva") == ("publicada", "2026-12-22", "2026-12-22")
        assert como(soporte, "publicar-desde-el-mail") == ("publicada", "2026-12-22", "2026-12-22")
        assert como(soporte, "ramiro-aprende-rrss") == ("publicada", "2026-12-22", "2026-12-22")
        assert _etapa_de(soporte, "ramiro-aprende-rrss")["prs"] == [PR + "253"]
        assert como(soporte, "cronograma") == ("en_curso", "2026-12-22", None)
        # Sin tarjeta: los Excels publicados el 22/12 sin inicio inventado; el cruce, frenado.
        assert como(mc, "excels") == ("publicada", None, "2026-12-22")
        assert _etapa_de(mc, "cruce-por-cedula")["estado"] == "frenada"
        # Ninguna fecha estimada inventada: la pantalla dice cuántas faltan.
        assert all(e["fin_estimado"] is None for p in (vip, soporte, mc) for e in p["etapas"])
        assert vip["sin_estimar"] == 3 and not any(e["desfasada"] for p in (vip, soporte, mc) for e in p["etapas"])
        # El historial de la etapa 4: de «en fila» a «publicada» de una, desde la pizarra y con la tarjeta.
        e4 = (await g.ivan.get(f"/escuadron/proyectos/etapas/{_etapa_de(vip, 'etapa-4')['id']}")).json()
        estados_h = [(h["antes"], h["despues"], h["origen"]) for h in e4["historial"] if h["campo"] == "estado"]
        assert estados_h == [("en_fila", "publicada", "pizarra")]
        fin = next(h for h in e4["historial"] if h["campo"] == "fin_real")
        assert fin["motivo"] == f"La tarjeta #{ids[13]} se publicó el 22/12 a las 13:18." and fin["tarjeta_id"] == ids[13]
        inicio = next(h for h in e4["historial"] if h["campo"] == "inicio_real")
        assert inicio["origen"] == "precarga" and "PR #250" in inicio["motivo"]
        # Otra vez: nada nuevo (ni proyectos, ni etapas, ni historial).
        antes = len(e4["historial"])
        assert (await precargar(ids))["proyectos"] == []
        async with d.Sesion() as s:
            assert await ep.sincronizar(s) == 0
            await s.commit()
        e4 = (await g.ivan.get(f"/escuadron/proyectos/etapas/{_etapa_de(vip, 'etapa-4')['id']}")).json()
        assert len(e4["historial"]) == antes
    correr(prueba)


@_con_base
def test_la_carga_se_corre_de_nuevo_sin_error_ni_pasos_inventados():
    """La revisión del 22/12: la carga ponía el estado del archivo aunque la tarjeta ya hubiera movido la etapa (en el
    historial, «En fila → En curso» y en el mismo segundo «En curso → Publicada») y la 2.ª vuelta daba 422."""
    async def prueba(d):
        g = await _gente(d)
        hecha = datetime(2026, 12, 22, 16, 18, tzinfo=timezone.utc)   # 13:18 en Montevideo
        t = await _tarjeta_en_la_pizarra(d, "Etapa cuatro, ya publicada", "hecho", hecha, PR + "950")
        clave = f"recarga-{d.sufijo}"
        carga = {"proyectos": [{"clave": clave, "titulo": "Recarga: de prueba", "etapas": [
            {"clave": "etapa-4", "titulo": "La cuarta", "estado": "en_curso", "inicio_real": "2026-12-22",
             "tarjetas": [t]},
            {"clave": "sin-tarjeta", "titulo": "Sin tarjeta", "estado": "en_curso", "inicio_real": "2026-12-21"}]}]}
        for vuelta in (1, 2):
            r = await g.agente.post("/escuadron/proyectos/cargar", json=carga)
            assert r.status_code == 200, (vuelta, r.text)
            assert {(x["etapa"], x["campo"]) for x in r.json()["sin_tocar"]} == {("etapa-4", "estado")}
            if vuelta == 2:
                assert [c for c in r.json()["cambios"]] == []
        p = _proyecto((await g.ivan.get("/escuadron/proyectos")).json(), clave)
        e4 = _etapa_de(p, "etapa-4")
        assert (e4["estado"], e4["fin_real"]) == ("publicada", "2026-12-22")
        h = (await g.ivan.get(f"/escuadron/proyectos/etapas/{e4['id']}")).json()["historial"]
        assert [(x["antes"], x["despues"]) for x in h if x["campo"] == "estado"] == [("en_fila", "publicada")]
        # Una persona la corre a mano y la carga vuelve con lo viejo: no la pisa sin motivo, y lo dice.
        sin = _etapa_de(p, "sin-tarjeta")
        r = await g.ivan.patch(f"/escuadron/proyectos/etapas/{sin['id']}",
                               json={"inicio_real": "2026-12-20", "motivo": "Arrancó antes"})
        assert r.status_code == 200, r.text
        r = await g.agente.post("/escuadron/proyectos/cargar", json=carga)
        assert r.status_code == 200, r.text
        assert ("sin-tarjeta", "inicio_real") in {(x["etapa"], x["campo"]) for x in r.json()["sin_tocar"]}
        assert _etapa_de(_proyecto((await g.ivan.get("/escuadron/proyectos")).json(), clave),
                         "sin-tarjeta")["inicio_real"] == "2026-12-20"
    correr(prueba)


@_con_base
def test_cuando_ivan_dice_que_no_y_cuando_una_parte_espera_a_ivan(monkeypatch):
    """La revisión del 22/12: si Ivan dice NO, la etapa lo seguía esperando (al 90 % y con «Ver el PR» de lo que
    rechazó); y una parte que espera a Ivan no aparecía si otra de la misma etapa seguía en curso."""
    async def prueba(d):
        g = await _gente(d)
        monkeypatch.setattr(escuadron_pizarra.settings, "QUIEN_PUBLICA_ID", g.ivan_u.id)
        sola = await _tarjeta_en_la_pizarra(d, "Una sola, espera a Ivan", "para_ivan", pr=PR + "960")
        partes = [await _tarjeta_en_la_pizarra(d, f"Parte {n}", "en_curso") for n in (1, 2, 3)]
        r = await g.agente.post("/escuadron/proyectos/cargar", json={"proyectos": [{
            "clave": f"decide-{d.sufijo}", "titulo": "Decide: de prueba", "etapas": [
                {"clave": "sola", "titulo": "Sola", "nombre_corto": "Sola", "tarjetas": [sola]},
                {"clave": "en-tres", "titulo": "En tres", "nombre_corto": "En tres", "tarjetas": partes}]}]})
        assert r.status_code == 200, r.text

        async def ver():
            datos = (await g.ivan.get("/escuadron/proyectos")).json()
            return datos, _proyecto(datos, f"decide-{d.sufijo}")

        datos, p = await ver()
        assert datos["es_quien_publica"] is True
        assert _etapa_de(p, "sola")["estado"] == "para_ivan"
        # Una parte de tres pasa a esperar a Ivan: la etapa sigue en curso, pero se ve.
        assert (await g.agente.patch(f"/escuadron/pizarra/{partes[1]}", json={"estado": "para_ivan",
                                                                           "pr": PR + "961"})).status_code == 200
        datos, p = await ver()
        tres = _etapa_de(p, "en-tres")
        assert (tres["estado"], tres["porcentaje"], tres["partes_para_ivan"]) == ("en_curso", 30, 1)
        espera = {(x["etapa_id"], x["tarjeta_id"], x["parte"]) for x in datos["esperando_a_ivan"]}
        assert (tres["id"], partes[1], True) in espera and (_etapa_de(p, "sola")["id"], sola, False) in espera
        assert "(1 parte espera a Ivan)" in p["resumen"] or "espera a Ivan" in p["resumen"]
        # Ivan dice NO a la sola: deja de esperarlo, queda frenada y lo dice.
        r = await g.ivan.post(f"/escuadron/pizarra/{sola}/decision", json={"decision": "no"})
        assert r.status_code == 200, r.text
        r = await g.agente.patch(f"/escuadron/pizarra/{sola}", json={
            "decision_resultado": "hecha", "estado": "descartado", "decision_nota": "Ivan dijo que no.",
            "decision_at": r.json()["decision_at"]})
        assert r.status_code == 200, r.text
        datos, p = await ver()
        e = _etapa_de(p, "sola")
        assert e["estado"] == "frenada" and f"#{sola}" in e["esperando_a"] and e["porcentaje"] < 90
        assert all(x["etapa_id"] != e["id"] for x in datos["esperando_a_ivan"])
        # En la de tres: se descarta la que esperaba y las otras dos se publican: publicada (no «en curso» al 99 %).
        assert (await g.agente.patch(f"/escuadron/pizarra/{partes[1]}", json={"estado": "descartado"})).status_code == 200
        for t in (partes[0], partes[2]):
            assert (await g.agente.patch(f"/escuadron/pizarra/{t}", json={"estado": "hecho"})).status_code == 200
        _, p = await ver()
        assert _etapa_de(p, "en-tres")["estado"] == "publicada"
        # Otro superadmin que no es Ivan no ve «Te toca a vos».
        otro = await _persona(d, "Otro Superadmin", permisos=("escuadron.oficina", "calendario.view"))
        async with d.Sesion() as s:
            (await s.get(User, otro.id)).is_superuser = True
            await s.commit()
        assert (await Cliente(d.http, otro).get("/escuadron/proyectos")).json()["es_quien_publica"] is False
    correr(prueba)


@_con_base
def test_el_inicio_real_sale_de_la_tarjeta_aunque_se_enganche_andando():
    """La revisión del 22/12: el inicio real solo se ponía si la tarjeta pasaba a en curso después de engancharla. Una
    creada ya en curso, o enganchada andando, toma cuándo pasó a en curso; una que saltó a esperar a Ivan, cuándo se
    aprobó."""
    async def prueba(d):
        g = await _gente(d)
        async with d.Sesion() as s:
            creada = await escuadron_pizarra.anotar(s, "pedido", "Creada ya en curso", "", None, "en_curso")
            await s.commit()
            creada_id = creada.id
        assert creada.en_curso_at is not None
        andando = await _tarjeta_en_la_pizarra(d, "Pasó a en curso antes de engancharla")
        assert (await g.agente.patch(f"/escuadron/pizarra/{andando}", json={"estado": "en_curso"})).status_code == 200
        await _con_la_tarjeta(d, andando, en_curso_at=_mvd(20, 15, 0))
        salto = await _tarjeta_en_la_pizarra(d, "Saltó de aprobada a esperar a Ivan", "para_ivan", pr=PR + "970")
        await _con_la_tarjeta(d, salto, aprobado_at=_mvd(19, 22, 16))
        r = await g.agente.post("/escuadron/proyectos/cargar", json={"proyectos": [{
            "clave": f"inicio-{d.sufijo}", "titulo": "Inicio: de prueba", "etapas": [
                {"clave": "creada", "titulo": "Creada", "tarjetas": [creada_id]},
                {"clave": "andando", "titulo": "Andando", "tarjetas": [andando]},
                {"clave": "salto", "titulo": "Salto", "tarjetas": [salto]}]}]})
        assert r.status_code == 200, r.text
        p = _proyecto((await g.ivan.get("/escuadron/proyectos")).json(), f"inicio-{d.sufijo}")
        hoy = ep.dia_de(datetime.now(timezone.utc)).isoformat()
        assert _etapa_de(p, "creada")["inicio_real"] == hoy
        assert (_etapa_de(p, "andando")["estado"], _etapa_de(p, "andando")["inicio_real"]) == ("en_curso", "2026-12-20")
        assert (_etapa_de(p, "salto")["estado"], _etapa_de(p, "salto")["inicio_real"]) == ("para_ivan", "2026-12-19")
        h = (await g.ivan.get(f"/escuadron/proyectos/etapas/{_etapa_de(p, 'salto')['id']}")).json()["historial"]
        assert next(x["motivo"] for x in h if x["campo"] == "inicio_real") == (
            f"La tarjeta #{salto} se aprobó el 19/12 a las 22:16.")
    correr(prueba)


@_con_base
def test_lo_que_arrastraba_la_etapa_y_lo_que_faltaba_en_el_historial():
    """La revisión del 22/12: «esperando_a» no se borraba al salir de frenada, el porcentaje quedaba en 90 al volver
    de esperar a Ivan, y los cambios de PR, nombre corto, detalle u orden no quedaban en el historial. Y una
    publicación anterior al inicio cargado a mano deshacía el cambio sin avisar."""
    async def prueba(d):
        g = await _gente(d)
        t = await _tarjeta_en_la_pizarra(d, "La de la etapa", "en_curso")
        r = await g.ivan.post("/escuadron/proyectos", json={"clave": f"arrastre-{d.sufijo}", "titulo": "Arrastre"})
        pid = r.json()["id"]
        r = await g.ivan.post(f"/escuadron/proyectos/{pid}/etapas", json={"clave": "una", "titulo": "Una"})
        eid = r.json()["etapa"]["id"]
        ruta = f"/escuadron/proyectos/etapas/{eid}"
        # Frenada y vuelve a andar: lo que esperaba se borra (y queda en el historial).
        assert (await g.ivan.patch(ruta, json={"estado": "frenada", "esperando_a": "otra área"})).status_code == 200
        r = await g.ivan.patch(ruta, json={"estado": "en_curso", "porcentaje": 40})
        assert r.status_code == 200 and r.json()["etapa"]["esperando_a"] is None
        assert any(h["campo"] == "esperando_a" and h["despues"] is None and h["motivo"] == "Ya no está frenada."
                   for h in r.json()["historial"])
        # Lo descriptivo, al historial.
        r = await g.ivan.patch(ruta, json={"pr": PR + "980", "nombre_corto": "Etapa X", "detalle": "Algo más",
                                           "orden": 5})
        assert r.status_code == 200, r.text
        assert {h["campo"] for h in r.json()["historial"]} >= {"pr", "nombre_corto", "detalle", "orden"}
        # Espera a Ivan (90 %) y vuelve a en curso: vuelve al 40 que tenía.
        assert (await g.ivan.put(f"{ruta}/tarjetas", json={"tarjetas": [t]})).status_code == 200
        assert (await g.agente.patch(f"/escuadron/pizarra/{t}", json={"estado": "para_ivan"})).json()["estado"] == "para_ivan"
        assert (await g.ivan.get(ruta)).json()["etapa"]["porcentaje"] == 90
        assert (await g.agente.patch(f"/escuadron/pizarra/{t}", json={"estado": "en_curso"})).status_code == 200
        assert (await g.ivan.get(ruta)).json()["etapa"]["porcentaje"] == 40
        # Un inicio real cargado a mano después del día en que se publica: la pizarra no se traba, la etapa se publica
        # y el inicio pasa a ese día, con el porqué.
        r = await g.ivan.patch(ruta, json={"inicio_real": "2027-01-15", "motivo": "Mal cargado a propósito"})
        assert r.status_code == 200, r.text
        assert (await g.agente.patch(f"/escuadron/pizarra/{t}", json={"estado": "hecho"})).status_code == 200
        e = (await g.ivan.get(ruta)).json()
        hoy = ep.dia_de(datetime.now(timezone.utc)).isoformat()
        assert (e["etapa"]["estado"], e["etapa"]["inicio_real"], e["etapa"]["fin_real"]) == ("publicada", hoy, hoy)
        assert any(h["campo"] == "inicio_real" and "antes del inicio que estaba cargado" in h["motivo"]
                   for h in e["historial"])
    correr(prueba)


@_con_base
def test_al_arrancar_se_pone_al_dia_y_respeta_lo_frenado_a_mano():
    """Si el enganche se perdió un cambio, la etapa se ve desfasada y al arrancar el servidor se pone al día; una
    frenada a mano no se mueve salvo que las tarjetas digan publicada."""
    async def prueba(d):
        g = await _gente(d)
        a = await _tarjeta_en_la_pizarra(d, "Se perdió el cambio", "en_curso")
        b = await _tarjeta_en_la_pizarra(d, "Frenada a mano", "en_curso")
        r = await g.agente.post("/escuadron/proyectos/cargar", json={"proyectos": [{
            "clave": f"aldia-{d.sufijo}", "titulo": "Al día: de prueba", "etapas": [
                {"clave": "perdida", "titulo": "Perdida", "tarjetas": [a]},
                {"clave": "frenada", "titulo": "Frenada", "tarjetas": [b]}]}]})
        assert r.status_code == 200, r.text
        p = _proyecto((await g.ivan.get("/escuadron/proyectos")).json(), f"aldia-{d.sufijo}")
        fid = _etapa_de(p, "frenada")["id"]
        r = await g.ivan.patch(f"/escuadron/proyectos/etapas/{fid}",
                               json={"estado": "frenada", "esperando_a": "la otra área"})
        assert r.status_code == 200, r.text
        await _con_la_tarjeta(d, a, estado="hecho", decision_hecha_at=_mvd(22, 13, 18))
        p = _proyecto((await g.ivan.get("/escuadron/proyectos")).json(), f"aldia-{d.sufijo}")
        assert _etapa_de(p, "perdida")["desfasada"] == "publicada" and p["desfasadas"] == 1
        assert _etapa_de(p, "frenada")["desfasada"] is None
        async with d.Sesion() as s:
            await ep.sincronizar(s)
            await s.commit()
        p = _proyecto((await g.ivan.get("/escuadron/proyectos")).json(), f"aldia-{d.sufijo}")
        assert (_etapa_de(p, "perdida")["estado"], _etapa_de(p, "perdida")["fin_real"]) == ("publicada", "2026-12-22")
        assert _etapa_de(p, "frenada")["estado"] == "frenada"
        await _con_la_tarjeta(d, b, estado="hecho", decision_hecha_at=_mvd(22, 14, 0))
        async with d.Sesion() as s:
            await ep.sincronizar(s)
            await s.commit()
        p = _proyecto((await g.ivan.get("/escuadron/proyectos")).json(), f"aldia-{d.sufijo}")
        assert _etapa_de(p, "frenada")["estado"] == "publicada" and _etapa_de(p, "frenada")["esperando_a"] is None
    correr(prueba)
