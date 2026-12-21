"""La pizarra sin lo terminado (Ivan, 21/12/2026: «todas las tareas completadas deberían estar archivadas en la
biblioteca, deberían desaparecer de la pizarra, porque ocupan espacio al pedo»).

La pantalla lee GET /escuadron/pizarra?vista=abierta (solo lo abierto, y lo que Ivan decidió y el publicador
todavía no marcó) y la biblioteca, GET /escuadron/pizarra/terminados. GET /escuadron/pizarra sin `vista` sigue
trayendo todo: lo leen la rutina de los pedidos (pedidos.py) y el publicador (publicar_decisiones.py).

Las reglas y las rutas van sin base; el circuito entero, con una base Postgres (TEST_DATABASE_URL).
"""
import asyncio
import importlib.util
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import escuadron_pizarra as ep

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
RAIZ = Path(__file__).resolve().parents[2]


def _fila(estado, decision=None, hecha=None):
    return SimpleNamespace(estado=estado, decision=decision, decision_hecha_at=hecha)


def test_lo_abierto_va_en_la_pizarra_y_lo_terminado_no():
    for estado in ("anotado", "plan_listo", "aprobado", "en_curso", "para_ivan"):
        assert ep.esta_abierta(_fila(estado)), estado
    for estado in ("hecho", "descartado"):
        assert not ep.esta_abierta(_fila(estado)), estado
    # «Publicando…»: con una decisión de Ivan sin hacer, sigue a la vista hasta que el publicador la marca.
    assert ep.esta_abierta(_fila("hecho", "a_produccion"))
    assert not ep.esta_abierta(_fila("hecho", "a_produccion", hecha=datetime.now(timezone.utc)))
    assert not ep.esta_abierta(_fila("descartado", ""))
    assert ep.TERMINADOS == ("hecho", "descartado")


class _BaseDeMentira:
    """Lo justo para terminados(): ninguna fila, y anota qué pedido se buscó por id."""

    def __init__(self):
        self.buscados = []

    async def scalar(self, _consulta):
        return 0

    async def execute(self, _consulta):
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: []))

    async def get(self, _modelo, id_):
        self.buscados.append(id_)
        return None


def test_un_pedido_que_la_base_no_puede_tener_no_rompe_la_lista():
    """/escuadron?pedido=3000000000 (un link mal copiado): el id es un integer de Postgres, y buscarlo hacía que
    asyncpg tirara DataError (un 500 que se llevaba la lista entera de terminados). Ahora no se busca: no hay
    resaltado y la biblioteca dice «No encontré el pedido #N»."""
    base = _BaseDeMentira()
    r = asyncio.run(ep.terminados(base, True, None, resaltar=3_000_000_000))
    assert r["resaltado"] is None and r["items"] == [] and r["total"] == 0
    assert base.buscados == []
    # El más grande que puede haber sí se busca.
    asyncio.run(ep.terminados(base, True, None, resaltar=ep.MAX_ID))
    assert base.buscados == [2_147_483_647]


# ---------------------------------------------------------------------------
# Las rutas: qué lee cada una (sin base)
# ---------------------------------------------------------------------------

def _app(monkeypatch, usuario):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    llamadas = []

    async def base():
        yield SimpleNamespace()

    async def leer(_db, ve, _usuario, solo_de=None):
        llamadas.append(("leer", ve, solo_de))
        return {"pedido": [], "plan": []}

    async def leer_abierta(_db, ve, _usuario, solo_de=None):
        llamadas.append(("leer_abierta", ve, solo_de))
        return {"pedido": [], "plan": [], "terminados": 3, "recien_terminados": []}

    async def terminados(_db, ve, _usuario, **kw):
        llamadas.append(("terminados", kw))
        return {"items": [], "total": 0, "pagina": kw["pagina"], "por_pagina": 20, "resaltado": None}

    monkeypatch.setattr(rutas.escuadron_pizarra, "leer", leer)
    monkeypatch.setattr(rutas.escuadron_pizarra, "leer_abierta", leer_abierta)
    monkeypatch.setattr(rutas.escuadron_pizarra, "terminados", terminados)
    monkeypatch.setattr(rutas.escuadron_archivo, "ve_correos", lambda _u: True)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: usuario
    return TestClient(app), rutas.router.prefix, llamadas


def _usuario(*permisos):
    return SimpleNamespace(id=165, full_name="Valentina", permissions=list(permisos), is_superuser=False,
                           es_externo=False, mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)


def test_sin_vista_la_pizarra_trae_todo_como_siempre(monkeypatch):
    """Lo que leen las rutinas y el publicador no cambia: sin `vista`, `leer` (todo, lo terminado también)."""
    c, pre, llamadas = _app(monkeypatch, _usuario("escuadron.contar"))
    assert c.get(f"{pre}/pizarra").status_code == 200
    assert c.get(f"{pre}/pizarra", params={"vista": "todo"}).status_code == 200
    assert llamadas == [("leer", True, None), ("leer", True, None)]


def test_la_pantalla_pide_solo_lo_abierto(monkeypatch):
    c, pre, llamadas = _app(monkeypatch, _usuario("escuadron.oficina"))
    r = c.get(f"{pre}/pizarra", params={"vista": "abierta"})
    assert r.status_code == 200 and r.json()["terminados"] == 3
    assert llamadas == [("leer_abierta", True, None)]
    assert c.get(f"{pre}/pizarra", params={"vista": "cualquiera"}).status_code == 422


def test_sin_la_oficina_la_vista_abierta_tambien_trae_solo_lo_suyo(monkeypatch):
    """La pizarra abierta y «Tus pedidos» (el permiso de pedir alcanza solo), juntas: quien puede pedir cambios y no
    entra a la oficina recibe solo sus pedidos con `vista=abierta` también, no la pizarra de todos. Lo terminado de
    la biblioteca sigue siendo de la oficina: en «Tus pedidos» viene con sus pedidos (sin `vista`)."""
    c, pre, llamadas = _app(monkeypatch, _usuario("calendario.view", "escuadron.pedir"))
    assert c.get(f"{pre}/pizarra", params={"vista": "abierta"}).status_code == 200
    assert c.get(f"{pre}/pizarra", params={"mios": "true"}).status_code == 200
    assert llamadas == [("leer_abierta", True, 165), ("leer", True, 165)]
    assert c.get(f"{pre}/pizarra/terminados").status_code == 403
    # La oficina ve todo; con «mios», solo lo suyo, con la vista abierta o sin ella.
    c, pre, llamadas = _app(monkeypatch, _usuario("escuadron.oficina"))
    for params in ({"vista": "abierta"}, {"vista": "abierta", "mios": "true"}, {"mios": "true"}):
        assert c.get(f"{pre}/pizarra", params=params).status_code == 200
    assert llamadas == [("leer_abierta", True, None), ("leer_abierta", True, 165), ("leer", True, 165)]


def test_lo_terminado_lo_lee_quien_lee_la_pizarra(monkeypatch):
    c, pre, llamadas = _app(monkeypatch, _usuario("escuadron.oficina"))
    r = c.get(f"{pre}/pizarra/terminados", params={"pagina": 2, "q": "sucursal", "resaltar": 12})
    assert r.status_code == 200, r.text
    assert llamadas == [("terminados", {"pagina": 2, "q": "sucursal", "resaltar": 12})]
    assert c.get(f"{pre}/pizarra/terminados", params={"resaltar": 0}).status_code == 422
    # Un número enorme no es un error del pedido: la lista sale igual (sin resaltado, lo resuelve terminados()).
    llamadas.clear()
    assert c.get(f"{pre}/pizarra/terminados", params={"resaltar": 3_000_000_000}).status_code == 200
    assert llamadas == [("terminados", {"pagina": 1, "q": "", "resaltar": 3_000_000_000})]
    assert c.get(f"{pre}/pizarra/terminados", params={"pagina": 0}).status_code == 422
    # La cuenta de agente de las rutinas también (como la pizarra); quien no entra a la oficina, no.
    c, pre, _ = _app(monkeypatch, _usuario("escuadron.contar"))
    assert c.get(f"{pre}/pizarra/terminados").status_code == 200
    c, pre, _ = _app(monkeypatch, _usuario("calendario.view"))
    assert c.get(f"{pre}/pizarra/terminados").status_code == 403
    assert c.get(f"{pre}/pizarra", params={"vista": "abierta"}).status_code == 403


def _cargar_pedidos():
    ruta = RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts" / "pedidos.py"
    spec = importlib.util.spec_from_file_location("pedidos_de_la_rutina", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_la_rutina_y_el_publicador_siguen_leyendo_toda_la_pizarra():
    """pedidos.py (la rutina, y el publicador a través de él) lee GET /escuadron/pizarra sin `vista`: le llega
    todo, como antes. El publicador no lee la pizarra por su cuenta."""
    texto = (RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts" / "pedidos.py").read_text(encoding="utf-8")
    lecturas = re.findall(r'_pedir\("GET", "(/escuadron/pizarra[^"]*)"', texto)
    assert lecturas and set(lecturas) == {"/escuadron/pizarra"}
    publicador = (RAIZ / ".github" / "scripts" / "publicar_decisiones.py").read_text(encoding="utf-8")
    assert "decisiones_pendientes()" in publicador and "/escuadron/pizarra" not in publicador


# ---------------------------------------------------------------------------
# El circuito, con base
# ---------------------------------------------------------------------------

if URL:
    from sqlalchemy import select

    from app.models.pizarra_escuadron import PizarraEscuadron
    from app.models.user import User
    from test_tablero_agencia_api import Cliente, _persona, correr


@_con_base
def test_lo_terminado_pasa_a_la_biblioteca_y_las_decisiones_no_se_pierden(monkeypatch):
    async def prueba(d):
        ivan_u = await _persona(d, "Ivan Decide", permisos=("escuadron.oficina",))
        async with d.Sesion() as s:
            (await s.get(User, ivan_u.id)).is_superuser = True
            await s.commit()
        monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", ivan_u.id)
        ivan = Cliente(d.http, ivan_u)
        emi_u = await _persona(d, "Emi Admin", permisos=("escuadron.oficina", "platform.admin"))
        agente = Cliente(d.http, await _persona(d, "Valentina Agente", permisos=("escuadron.oficina", "escuadron.contar")))

        antes = (await ivan.get("/escuadron/pizarra", params={"vista": "abierta"})).json()
        terminados_antes = antes["terminados"]
        hace = datetime.now(timezone.utc) - timedelta(days=3)
        async with d.Sesion() as s:
            u = await s.get(User, emi_u.id)
            # Un pedido de cambio de cada estado del circuito, y dos del plan grande.
            ids = {}
            for estado in ("anotado", "plan_listo", "aprobado", "en_curso", "para_ivan"):
                f = await ep.pedir_cambio(s, "valentina", u, f"Pedido {estado}", "Algo para la sucursal")
                f.estado = estado
                ids[estado] = f.id
            viejo = await ep.anotar(s, "pedido", "Un pedido viejo, publicado", "Por sucursal", "Emi Admin", "hecho")
            viejo.plan = "1. Un filtro por sucursal"
            viejo.pr = "https://github.com/IvanCasaviejaTI/marketingTienda/pull/900"
            viejo.decision_nota = "Publicado: ya está en la plataforma."
            viejo.actualizado_at = hace
            descartado = await ep.anotar(s, "pedido", "Un pedido descartado", "", None, "descartado")
            descartado.actualizado_at = hace + timedelta(days=1)
            etapa_hecha = await ep.anotar(s, "plan", "Una etapa del plan, hecha", "", None, "hecho")
            etapa_hecha.actualizado_at = hace - timedelta(days=1)
            etapa_futura = await ep.anotar(s, "plan", "Una etapa para más adelante", "", None, "anotado")
            await s.commit()
            ids_terminados = {viejo.id, descartado.id, etapa_hecha.id}

        # La pantalla: solo lo abierto, en sus dos columnas; lo terminado, contado.
        r = await ivan.get("/escuadron/pizarra", params={"vista": "abierta"})
        assert r.status_code == 200, r.text
        abierta = r.json()
        en_pedidos = {x["id"] for x in abierta["pedido"]}
        assert set(ids.values()) <= en_pedidos and not (ids_terminados & en_pedidos)
        en_plan = {x["id"] for x in abierta["plan"]}
        assert etapa_futura.id in en_plan and etapa_hecha.id not in en_plan
        assert abierta["terminados"] == terminados_antes + 3
        assert all(x["estado"] not in ("hecho", "descartado") for x in abierta["pedido"] + abierta["plan"])

        # La biblioteca: del más reciente al más viejo, con el plan, el PR, la nota y cuándo terminó.
        r = await ivan.get("/escuadron/pizarra/terminados")
        assert r.status_code == 200, r.text
        lista = r.json()
        nuestros = [x for x in lista["items"] if x["id"] in ids_terminados]
        assert [x["id"] for x in nuestros] == [descartado.id, viejo.id, etapa_hecha.id]
        assert lista["total"] == terminados_antes + 3 and lista["resaltado"] is None
        publicado = next(x for x in nuestros if x["id"] == viejo.id)
        assert publicado["estado"] == "hecho" and publicado["plan"] == "1. Un filtro por sucursal"
        assert publicado["pr"].endswith("/pull/900") and publicado["decision_nota"].startswith("Publicado")
        assert publicado["terminado"] and publicado["quien"] == "Emi Admin"
        # Busca en el título, el detalle y el plan, sin importar mayúsculas (los comodines, en su propia prueba).
        r = await ivan.get("/escuadron/pizarra/terminados", params={"q": "filtro por SUCURSAL"})
        assert [x["id"] for x in r.json()["items"]] == [viejo.id]

        # El aviso de un pedido terminado (/escuadron?pedido=N): la biblioteca lo trae aparte.
        r = await ivan.get("/escuadron/pizarra/terminados", params={"resaltar": viejo.id, "q": "nada que ver"})
        assert r.json()["resaltado"]["id"] == viejo.id and r.json()["items"] == []
        # Uno abierto (o que no existe) no se resalta en la biblioteca: está en la pizarra.
        # Ni uno que la base no puede tener (un link mal copiado): la lista sale igual, sin un 500.
        for n in (ids["en_curso"], 999_999, 3_000_000_000):
            r = await ivan.get("/escuadron/pizarra/terminados", params={"resaltar": n})
            assert r.status_code == 200, r.text
            assert r.json()["resaltado"] is None and r.json()["total"] == terminados_antes + 3

        # Ivan decide «A producción»: mientras el publicador no la marca, sigue en la pizarra («Publicando…»).
        pedido = ids["para_ivan"]
        r = await agente.patch(f"/escuadron/pizarra/{pedido}",
                               json={"pr": "https://github.com/IvanCasaviejaTI/marketingTienda/pull/901"})
        assert r.status_code == 200, r.text
        r = await ivan.post(f"/escuadron/pizarra/{pedido}/decision", json={"decision": "a_produccion"})
        assert r.status_code == 200, r.text
        decision_at = r.json()["decision_at"]
        abierta = (await ivan.get("/escuadron/pizarra", params={"vista": "abierta"})).json()
        suyo = next(x for x in abierta["pedido"] if x["id"] == pedido)
        assert suyo["decision_pendiente"] and suyo["estado"] == "para_ivan"

        # Lo que leen la rutina y el publicador (sin `vista`): todo, con la decisión pendiente y lo terminado.
        modulo = _cargar_pedidos()
        todo = (await agente.get("/escuadron/pizarra")).json()
        modulo._pedir = lambda metodo, ruta, *a, **k: todo
        pendientes = modulo.decisiones_pendientes()
        assert [x["id"] for x in pendientes if x["id"] == pedido] == [pedido]
        assert modulo._titulo(viejo.id) == "Un pedido viejo, publicado"
        assert ids_terminados <= {x["id"] for x in todo["pedido"] + todo["plan"]}

        # El publicador la marca hecha: se va de la pizarra, a la biblioteca, y la pantalla sabe cómo terminó.
        r = await agente.patch(f"/escuadron/pizarra/{pedido}", json={
            "decision_resultado": "hecha", "estado": "hecho", "decision_nota": "Publicado: ya está en la plataforma.",
            "decision_at": decision_at})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            # Que sea la última en terminar (en la prueba todo pasa en una misma transacción, con la misma hora).
            (await s.get(PizarraEscuadron, pedido)).actualizado_at = datetime.now(timezone.utc) + timedelta(minutes=1)
            await s.commit()
        abierta = (await ivan.get("/escuadron/pizarra", params={"vista": "abierta"})).json()
        assert pedido not in {x["id"] for x in abierta["pedido"]}
        assert abierta["terminados"] == terminados_antes + 4
        assert abierta["recien_terminados"][0] == {"id": pedido, "estado": "hecho"}
        r = await ivan.get("/escuadron/pizarra/terminados", params={"resaltar": pedido})
        assert r.json()["items"][0]["id"] == pedido and r.json()["resaltado"]["estado"] == "hecho"
        # Y la rutina lo sigue viendo, ya hecho y sin decisión pendiente.
        todo = (await agente.get("/escuadron/pizarra")).json()
        modulo._pedir = lambda metodo, ruta, *a, **k: todo
        assert next(x for x in todo["pedido"] if x["id"] == pedido)["estado"] == "hecho"
        assert pedido not in {x["id"] for x in modulo.decisiones_pendientes()}

        # Terminado pero con una decisión sin hacer (no debería pasar): no se esconde hasta que se marca.
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, descartado.id)
            f.decision, f.decision_at, f.decision_hecha_at = "no", datetime.now(timezone.utc), None
            await s.commit()
        abierta = (await ivan.get("/escuadron/pizarra", params={"vista": "abierta"})).json()
        assert descartado.id in {x["id"] for x in abierta["pedido"]}
        terminados = (await ivan.get("/escuadron/pizarra/terminados")).json()
        assert descartado.id not in {x["id"] for x in terminados["items"]}
        async with d.Sesion() as s:
            filas = (await s.execute(select(PizarraEscuadron.id).where(PizarraEscuadron.id.in_(ids_terminados)))).all()
            assert len(filas) == 3   # nada se borra: lo terminado solo cambia de lugar
    correr(prueba)


@_con_base
def test_buscar_en_lo_terminado_toma_el_porcentaje_y_el_guion_bajo_como_letras():
    """«100%» busca eso, letra por letra: no encuentra «1000 productos». Sin el escape, el «%» sería un comodín
    (cualquier cosa) y la búsqueda traería las dos. Lo mismo con «_», que en SQL es «una letra cualquiera»."""
    async def prueba(d):
        ivan = Cliente(d.http, await _persona(d, "Ivan Busca", permisos=("escuadron.oficina",)))
        async with d.Sesion() as s:
            mil = await ep.anotar(s, "pedido", "Revisar los 1000 productos más vendidos", "", None, "hecho")
            cien = await ep.anotar(s, "pedido", "Bajar 100% el costo de envío", "", None, "hecho")
            guion = await ep.anotar(s, "plan", "Un filtro por sub_categoria", "", None, "hecho")
            letra = await ep.anotar(s, "plan", "Un filtro por subXcategoria", "", None, "descartado")
            await s.commit()

        async def encontrados(q):
            r = await ivan.get("/escuadron/pizarra/terminados", params={"q": q})
            assert r.status_code == 200, r.text
            return {x["id"] for x in r.json()["items"]}

        assert {mil.id, cien.id} <= await encontrados("100")
        con_porcentaje = await encontrados("100%")
        assert cien.id in con_porcentaje and mil.id not in con_porcentaje
        assert {guion.id, letra.id} <= await encontrados("filtro por sub")
        con_guion = await encontrados("sub_cat")
        assert guion.id in con_guion and letra.id not in con_guion
    correr(prueba)
