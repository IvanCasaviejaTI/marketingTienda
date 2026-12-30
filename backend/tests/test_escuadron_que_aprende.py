"""El Escuadrón que aprende (Ivan, 30/12/2026): la hora de estudio, la biblioteca de lo aprendido y la memoria de cada
uno. Sin base y sin red (lo que necesita Postgres está en test_biblioteca_db.py):

- la lección: su clave (la misma el mismo día no se duplica), que cada una diga de dónde salió con un link https
  público, que nunca entre Clientes VIP y que el texto se arme y se vuelva a leer igual;
- lo que lee cada uno antes de trabajar: corto, con su memoria y lo último que estudió, con la fuente;
- a quién le toca la hora de estudio (Valentina, Ramiro y Lucía primero);
- la copia en el Drive de las lechuzas (con la API de Drive falsa): una carpeta por integrante, lo que ya está no se
  sube de nuevo, y si el Drive no está o falla, la lección queda igual;
- las rutas de las rutinas (la cuenta de agente) y la memoria del oficio de los ocho;
- el skill: el script de la hora de estudio (revisa lo mismo que la plataforma) y el temario de cada uno;
- que las rutinas de la mañana, el día y la noche lean lo que sabe cada uno antes de trabajar.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import biblioteca as b
from app.services import escuadron

RAIZ = Path(__file__).resolve().parents[2]
SKILL = RAIZ / ".claude" / "skills" / "hora-de-estudio"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from drive_falso import DriveFalso, drive_de_prueba  # noqa: E402

FUENTE = {"titulo": "Understanding SC 2.4.11: Focus Not Obscured", "url": "https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html"}
LECCION = {
    "tema": "WCAG 2.2: el foco no puede quedar tapado",
    "resumen": "Con WCAG 2.2, el elemento que tiene el foco del teclado no puede quedar tapado del todo por algo fijo.",
    "como_se_aplica": "En la pizarra, el pie fijo del celular tapa el botón con foco: hay que dejarle lugar.",
    "fuentes": [FUENTE, {"titulo": "", "url": "https://web.dev/learn/accessibility/focus"}],
    "origen": "estudio",
    "motivo": "Hora de estudio: lo siguiente del temario.",
    "tema_id": "ramiro-wcag-22-novedades",
}
# Un martes de diciembre a las 15 de Montevideo.
AHORA = datetime(2026, 12, 29, 18, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# La lección
# ---------------------------------------------------------------------------

def test_la_clave_es_la_misma_el_mismo_dia_y_el_mismo_tema():
    assert b.slug("Elasticidad precio: ¿qué es?") == "elasticidad-precio-que-es"
    assert b.slug("") == "leccion" and len(b.slug("a" * 300)) == 60
    clave = b.clave_de("ramiro", date(2026, 12, 29), "ramiro-wcag-22-novedades")
    assert clave == "leccion:ramiro:2026-12-29:ramiro-wcag-22-novedades"
    assert b.partes_de_la_clave(clave) == ("ramiro", "2026-12-29", "ramiro-wcag-22-novedades")
    assert b.partes_de_la_clave("pr:190") is None and b.partes_de_la_clave(None) is None
    # El día es el de Montevideo: a las 2 de la mañana UTC todavía es el día anterior.
    madrugada = datetime(2026, 12, 30, 2, 0, tzinfo=timezone.utc)
    assert b.fila_de_leccion("ramiro", LECCION, madrugada)["clave"].startswith("leccion:ramiro:2026-12-29:")
    # Sin tema_id, el tema en minúsculas; con el mismo tema, la misma clave (se pisa al reintentar).
    sin_id = {**LECCION, "tema_id": None}
    assert b.fila_de_leccion("ramiro", sin_id, AHORA)["clave"] == "leccion:ramiro:2026-12-29:wcag-2-2-el-foco-no-puede-quedar-tapado"
    assert b.fila_de_leccion("ramiro", sin_id, AHORA)["clave"] == b.fila_de_leccion("ramiro", sin_id, AHORA)["clave"]


@pytest.mark.parametrize("url", [
    "https://support.google.com/google-ads/answer/1", "https://www.w3.org/WAI/", "https://ine.gub.uy/ipc?x=1#a",
])
def test_una_fuente_es_un_link_https_publico(url):
    assert b.fuente_valida(url)


@pytest.mark.parametrize("url", [
    "http://support.google.com/x", "https://localhost/x", "https://127.0.0.1/x", "https://10.0.0.5/x",
    "https://[::1]/x", "https://usuario:clave@sitio.com/x", "https://sitio.com/con espacio", "javascript:alert(1)",
    "ftp://sitio.com/x", "https://intranet/x", "https://algo.local/x", "", None, "https://x.com/" + "a" * 600,
])
def test_lo_que_no_es_una_fuente(url):
    assert not b.fuente_valida(url)


def test_cada_leccion_dice_de_donde_salio_y_nunca_clientes_vip():
    for malo, porque in (
        ({**LECCION, "fuentes": []}, "fuente"),
        ({**LECCION, "fuentes": [{"titulo": "Algo", "url": "http://inseguro.com"}]}, "Algo"),
        ({**LECCION, "origen": "copiado"}, "origen"),
        ({**LECCION, "tema": "Clientes VIP: la recencia"}, "confidencial"),
        ({**LECCION, "como_se_aplica": "Sirve para el informe VIP del mes."}, "confidencial"),
    ):
        with pytest.raises(ValueError, match=porque):
            b.fila_de_leccion("ramiro", malo, AHORA)
    with pytest.raises(ValueError, match="no está en el Escuadrón"):
        b.fila_de_leccion("dona_tina", LECCION, AHORA)
    # «Vipera» o «servicio» no son VIP.
    assert not b.es_confidencial("Las víboras (vipera) y el servicio al cliente")


def test_la_fila_del_archivo_y_como_la_leen_las_rutinas():
    fila = b.fila_de_leccion("ramiro", LECCION, AHORA)
    assert (fila["tipo"], fila["autores"], fila["estado"], fila["pr"]) == ("leccion", "ramiro", "estudio", None)
    assert fila["url"] == FUENTE["url"] and fila["titulo"] == LECCION["tema"]
    # El texto: el resumen primero (es lo que se ve en la lista), y las secciones con sus links.
    assert fila["texto"].startswith(LECCION["resumen"])
    assert "### Cómo se aplica en Tienda Inglesa" in fila["texto"] and "### Por qué lo estudié" in fila["texto"]
    assert f"- [{FUENTE['titulo']}]({FUENTE['url']})" in fila["texto"]
    # Sin título, el nombre del sitio.
    assert "- [web.dev](https://web.dev/learn/accessibility/focus)" in fila["texto"]
    leida = b.como_leccion(fila)
    assert leida["agente"] == "ramiro" and leida["fecha"] == "2026-12-29" and leida["tema_id"] == "ramiro-wcag-22-novedades"
    assert (leida["resumen"], leida["como_se_aplica"], leida["motivo"]) == (
        LECCION["resumen"], LECCION["como_se_aplica"], LECCION["motivo"])
    assert leida["fuentes"][0] == FUENTE and leida["sitio"] == "w3.org" and leida["origen"] == "estudio"


def test_el_texto_aguanta_titulos_y_links_raros():
    fuentes = [{"titulo": "Guía [beta] de anuncios", "url": "https://sitio.com/a_(b)"}]
    texto = b.texto_de_leccion("Un resumen\n\n\n\ncon párrafos.\n## Un título suelto", "Se aplica así.", fuentes, "",
                               "investigacion")
    assert "## Un título suelto" not in texto and "Un título suelto" in texto
    assert "Por qué lo" not in texto            # sin motivo, sin la sección
    partes = b.partes_de_leccion(texto)
    assert partes["fuentes"] == [{"titulo": "Guía (beta) de anuncios", "url": "https://sitio.com/a_(b)"}]
    assert partes["resumen"] == "Un resumen\n\ncon párrafos.\nUn título suelto"
    investigada = b.texto_de_leccion("R" * 50, "Aplica.", fuentes, "No sabía si…", "investigacion")
    assert b.partes_de_leccion(investigada)["motivo"] == "No sabía si…" and "### Por qué lo busqué" in investigada


# ---------------------------------------------------------------------------
# Lo que sabe cada uno, y a quién le toca estudiar
# ---------------------------------------------------------------------------

def _nota(tema, texto, fuente=""):
    return SimpleNamespace(tema=tema, texto=texto, fuente=fuente)


def test_lo_que_lee_antes_de_trabajar_es_corto_y_dice_de_donde_salio():
    hoy = date(2026, 12, 30)
    vacio = b.texto_lo_que_sabe("Ramiro", [], [], [], 0, hoy)
    assert vacio.startswith("LO QUE SABE RAMIRO") and "Todavía no tiene nada anotado" in vacio
    leccion = b.como_leccion(b.fila_de_leccion("ramiro", LECCION, AHORA))
    texto = b.texto_lo_que_sabe(
        "Ramiro", [_nota("Foco", "Probar que el foco\n no quede tapado.", "mail de Ivan del 30/12")],
        [_nota("Placas: precios", "Leer los centavos aparte.")], [leccion], 2, hoy)
    assert "al 30/12/2026" in texto and "si un dato de ahora lo contradice, manda el dato" in texto
    assert "- Foco: Probar que el foco no quede tapado. (mail de Ivan del 30/12)" in texto
    assert "- Placas: precios: Leer los centavos aparte." in texto
    assert "- 29/12 · WCAG 2.2: el foco no puede quedar tapado:" in texto and "(fuente: w3.org)" in texto
    assert "2 tema(s) anotados para su próxima hora de estudio" in texto
    muchas = [_nota(f"tema {i}", "x" * 400) for i in range(100)]
    assert len(b.texto_lo_que_sabe("Ramiro", muchas, muchas, [leccion] * 20, 0, hoy)) <= b.MAX_LO_QUE_SABE


def test_a_quien_le_toca_valentina_ramiro_y_lucia_primero():
    def semana(*ya):
        return [{"agente": c, "estudios_semana": 1 if c in ya else 0} for c in escuadron.POR_CLAVE]

    assert [a["agente"] for a in b.turnos(semana())][:3] == ["valentina", "ramiro", "lucia"]
    assert [a["agente"] for a in b.turnos(semana())] == list(b.ORDEN)
    assert b.turnos(semana("valentina", "ramiro"))[0]["agente"] == "lucia"
    assert b.turnos(semana(*escuadron.POR_CLAVE)) == []
    assert set(b.ORDEN) == set(escuadron.POR_CLAVE)
    assert b.lunes_de(date(2027, 1, 3)) == date(2026, 12, 28)       # el domingo es de la semana que empezó el lunes


def test_lo_de_las_tareas_con_la_api_entra_y_clientes_vip_no():
    assert b.ambitos_de_tareas("valentina") == ("precios", "finanzas", "campanas")
    assert b.ambitos_de_tareas("lucia") == ("cenefas",) and b.ambitos_de_tareas("ramiro") == ("rrss",)
    assert b.ambitos_de_tareas("clara") == ()
    assert "clientes_vip" not in b.ambitos_de_tareas("valentina")


# ---------------------------------------------------------------------------
# La copia en el Drive de las lechuzas
# ---------------------------------------------------------------------------

def _para_el_drive(agente, tema, dia="2026-12-29"):
    fila = b.fila_de_leccion(agente, {**LECCION, "tema": tema, "tema_id": None}, AHORA)
    fila["clave"] = fila["clave"].replace("2026-12-29", dia)
    return b.como_para_el_drive(fila)


def test_el_nombre_en_el_drive_y_nada_que_suene_a_clientes():
    # Lo que no puede ir en un nombre de archivo (la barra, los dos puntos) se va.
    assert b.nombre_en_drive(_para_el_drive("ramiro", "WCAG 2.2: foco / teclado")) == "2026-12-29 · WCAG 2.2 foco teclado.md"
    con_clientes = b.nombre_en_drive(_para_el_drive("lucia", "Fidelidad de los clientes en redes"))
    assert re.fullmatch(r"2026-12-29 · lección [0-9a-f]{8}\.md", con_clientes)
    contenido = b.contenido_en_drive(_para_el_drive("ramiro", "WCAG 2.2"))
    assert contenido.startswith("# WCAG 2.2\n\nRamiro · Hora de estudio · 29/12/2026\n\n") and FUENTE["url"] in contenido


def test_al_drive_una_carpeta_por_integrante_y_lo_que_ya_esta_no_se_sube_de_nuevo():
    drive, api, _ = drive_de_prueba(tramo=256 * 1024)
    lecciones = [_para_el_drive("ramiro", "Foco"), _para_el_drive("ramiro", "Contraste"),
                 _para_el_drive("valentina", "IPC del INE")]
    r = b.al_drive(drive, lecciones)
    assert (r["estado"], r["subidas"], r["ya_estaban"], r["faltan"]) == ("al_dia", 3, 0, 0)
    raiz = api.buscar(b.RAIZ_DRIVE)
    ramiro, valentina = api.buscar("Ramiro", raiz["id"]), api.buscar("Valentina", raiz["id"])
    assert sorted(f["name"] for f in api.hijos(ramiro["id"], carpeta=False)) == [
        "2026-12-29 · Contraste.md", "2026-12-29 · Foco.md"]
    subido = api.hijos(valentina["id"], carpeta=False)[0]
    assert subido["datos"].decode("utf-8").startswith("# IPC del INE\n\nValentina · Hora de estudio")
    assert r["carpeta"].endswith(raiz["id"])
    # La carpeta no se comparte con nadie: la ve solo la casilla del Escuadrón.
    assert not raiz["permisos"] and not ramiro["permisos"]
    # La segunda vez no sube nada: ya estaban.
    otra = b.al_drive(drive, lecciones)
    assert (otra["subidas"], otra["ya_estaban"]) == (0, 3) and len(api.hijos(ramiro["id"], carpeta=False)) == 2
    # Con tope, lo que no entra queda para la próxima.
    nuevas = [_para_el_drive("clara", f"Tema {i}") for i in range(4)]
    parcial = b.al_drive(drive, nuevas, tope=3)
    assert (parcial["estado"], parcial["subidas"], parcial["faltan"]) == ("faltan", 3, 1)
    assert b.al_drive(drive, nuevas, tope=3)["subidas"] == 1


def test_sin_el_drive_o_si_falla_la_leccion_queda_igual(monkeypatch):
    de = b.drive_modulo()
    monkeypatch.setattr(de, "hay_drive", lambda env=None: False)
    assert asyncio.run(b.copiar_al_drive([_para_el_drive("ramiro", "Foco")]))["estado"] == "sin_drive"
    monkeypatch.setattr(de, "hay_drive", lambda env=None: True)
    assert asyncio.run(b.copiar_al_drive([]))["estado"] == "al_dia"
    api = DriveFalso()
    api.sin_permiso = True
    monkeypatch.setattr(de.Drive, "conectar", classmethod(lambda cls, *a, **k: drive_de_prueba(api)[0]))
    r = asyncio.run(b.copiar_al_drive([_para_el_drive("ramiro", "Foco")]))
    assert r["estado"] == "fallo" and r["detalle"].startswith("SinPermiso")
    # Nunca el secreto ni el permiso duradero (en drive_de_prueba son «secreto» y «permiso»).
    assert "secreto" not in r["detalle"] and "permiso" not in r["detalle"].replace("SinPermiso", "")
    # Si tarda, «sigue» (la copia termina de fondo) y no hace esperar más.
    import time

    def lento(cls, *a, **k):
        time.sleep(0.5)
        return drive_de_prueba()[0]

    monkeypatch.setattr(de.Drive, "conectar", classmethod(lento))
    assert asyncio.run(b.copiar_al_drive([_para_el_drive("ramiro", "Foco")], plazo=0.05))["estado"] == "sigue"


# ---------------------------------------------------------------------------
# Las rutas de las rutinas
# ---------------------------------------------------------------------------

def _usuario(*permisos, uid=7):
    return SimpleNamespace(id=uid, full_name="X", permissions=list(permisos), is_superuser=False, es_externo=False,
                           mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)


@pytest.fixture
def cliente(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import agentes as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    estado = {"usuario": _usuario("escuadron.contar"), "guardadas": [], "drive": [], "commits": 0}

    class Base:
        async def execute(self, _consulta):
            return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: []), rowcount=0)

        async def commit(self):
            estado["commits"] += 1

    async def base():
        yield Base()

    async def guardar(db, agente, cuerpo, ahora=None):
        fila = b.fila_de_leccion(agente, cuerpo, AHORA)
        estado["guardadas"].append(fila)
        return fila

    async def lecciones(db, agente=None, limite=50):
        return [SimpleNamespace(**f) for f in estado["guardadas"] if agente in (None, f["autores"])][:limite]

    async def copiar(filas, plazo=b.PLAZO_DRIVE_S):
        estado["drive"].append([f["clave"] for f in filas])
        return {"estado": "al_dia", "subidas": len(filas), "ya_estaban": 0, "faltan": 0}

    async def lo_que_sabe(db, agente, hoy=None):
        return {"agente": agente, "texto": f"LO QUE SABE {agente.upper()}"}

    async def semana(db, desde):
        estado["desde"] = desde
        return [{"agente": c, "nombre": i.nombre, "estudios_semana": int(c == "valentina")}
                for c, i in escuadron.POR_CLAVE.items()]

    monkeypatch.setattr(b, "guardar_leccion", guardar)
    monkeypatch.setattr(b, "lecciones", lecciones)
    monkeypatch.setattr(b, "copiar_al_drive", copiar)
    monkeypatch.setattr(b, "lo_que_sabe", lo_que_sabe)
    monkeypatch.setattr(b, "semana", semana)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    return TestClient(app), estado


def test_la_rutina_guarda_una_leccion_y_se_copia_al_drive(cliente):
    c, estado = cliente
    r = c.post("/agentes/ramiro/lecciones", json=LECCION)
    assert r.status_code == 201, r.text
    datos = r.json()
    assert datos["clave"] == "leccion:ramiro:2026-12-29:ramiro-wcag-22-novedades" and datos["sitio"] == "w3.org"
    assert datos["drive"]["estado"] == "al_dia" and estado["drive"] == [[datos["clave"]]]
    assert estado["commits"] == 1          # se guarda antes de ir al Drive
    assert c.get("/agentes/ramiro/lecciones").json()[0]["tema"] == LECCION["tema"]
    assert c.get("/agentes/valentina/lecciones").json() == []


@pytest.mark.parametrize("cambio, codigo", [
    ({"fuentes": []}, 422),
    ({"fuentes": [{"titulo": "x", "url": "http://inseguro.com/a"}]}, 422),
    ({"tema": "Clientes VIP: frecuencia"}, 422),
    ({"resumen": "corto"}, 422),
    ({"origen": "copiado"}, 422),
    ({"tema_id": "Con Mayúsculas"}, 422),
    ({"fuentes": [FUENTE] * 9}, 422),
])
def test_lo_que_no_se_guarda(cliente, cambio, codigo):
    c, estado = cliente
    assert c.post("/agentes/ramiro/lecciones", json={**LECCION, **cambio}).status_code == codigo
    assert estado["guardadas"] == [] and estado["drive"] == []


def test_lo_que_sabe_y_a_quien_le_toca(cliente):
    c, estado = cliente
    assert c.get("/agentes/martina/lo-que-sabe").json()["texto"] == "LO QUE SABE MARTINA"
    assert c.get("/agentes/dona_tina/lo-que-sabe").status_code == 404
    assert c.post("/agentes/dona_tina/lecciones", json=LECCION).status_code == 404
    semana = c.get("/agentes/biblioteca/semana", params={"desde": "2026-12-28"}).json()
    assert semana["desde"] == "2026-12-28" and semana["le_toca"][0] == "ramiro"   # Valentina ya estudió
    assert "valentina" not in semana["le_toca"] and len(semana["le_toca"]) == 7
    # Sin `desde`, el lunes de esta semana en Montevideo.
    c.get("/agentes/biblioteca/semana")
    assert estado["desde"].weekday() == 0
    assert c.post("/agentes/biblioteca/al-drive").json()["estado"] == "al_dia"


def test_la_memoria_del_oficio_la_tienen_los_ocho(cliente):
    c, _ = cliente
    for clave in escuadron.POR_CLAVE:
        for ambito in ("oficio", "para_estudiar"):
            assert c.get(f"/agentes/{clave}/memoria", params={"ambito": ambito}).status_code == 200, (clave, ambito)
    assert c.get("/agentes/dona_tina/memoria", params={"ambito": "oficio"}).status_code == 404
    # Lo de antes sigue igual: cada uno sus ámbitos de la API, y Clientes VIP nunca acá.
    assert c.get("/agentes/lucia/memoria", params={"ambito": "precios"}).status_code == 404
    assert c.get("/agentes/valentina/memoria", params={"ambito": "clientes_vip"}).status_code == 404


def test_sin_ser_agente_ni_admin_no_se_entra(cliente):
    c, estado = cliente
    estado["usuario"] = _usuario("calendario.view", "escuadron.oficina")
    for metodo, ruta in (("get", "/agentes/ramiro/lecciones"), ("get", "/agentes/ramiro/lo-que-sabe"),
                         ("get", "/agentes/biblioteca/semana"), ("post", "/agentes/biblioteca/al-drive")):
        assert getattr(c, metodo)(ruta).status_code == 403, ruta
    assert c.post("/agentes/ramiro/lecciones", json=LECCION).status_code == 403
    assert estado["guardadas"] == []


# ---------------------------------------------------------------------------
# El skill: el script de la hora de estudio y el temario
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def estudio():
    spec = importlib.util.spec_from_file_location("estudio_del_escuadron", SKILL / "scripts" / "estudio.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_el_script_revisa_lo_mismo_que_la_plataforma(estudio):
    from app.api.routes.agentes import LeccionNueva

    assert estudio.revisar_leccion(LECCION) == []
    for campo, (minimo, maximo) in estudio.LARGOS.items():
        restricciones = {type(m).__name__: m for m in LeccionNueva.model_fields[campo].metadata}
        assert getattr(restricciones.get("MinLen"), "min_length", 0) == minimo, campo
        assert restricciones["MaxLen"].max_length == maximo, campo
    assert estudio.MAX_FUENTES == b.MAX_FUENTES
    for url in ("https://support.google.com/x", "http://a.com", "https://127.0.0.1/", "https://intranet/x",
                "https://u:c@a.com/", "https://a.local/x", ""):
        assert estudio.fuente_valida(url) == b.fuente_valida(url), url
    problemas = estudio.revisar_leccion({**LECCION, "resumen": "corto", "fuentes": [{"url": "http://a.com"}],
                                         "tema": "Clientes VIP", "tema_id": "Malo"})
    assert len(problemas) == 4 and any("confidencial" in p for p in problemas)
    assert estudio.revisar_leccion([]) and estudio.revisar_leccion({**LECCION, "fuentes": []})


def test_el_temario_de_cada_uno(estudio):
    temario = estudio.cargar_temario()
    assert set(temario["agentes"]) == set(escuadron.POR_CLAVE)
    # Las áreas que pidió Ivan.
    assert "precios" in temario["agentes"]["valentina"]["area"].lower()
    assert "accesibilidad" in temario["agentes"]["ramiro"]["area"].lower()
    assert "marketing" in temario["agentes"]["lucia"]["area"].lower()
    ids = []
    for clave, suyo in temario["agentes"].items():
        assert suyo["area"] and suyo["para_que"] and len(suyo["temas"]) >= 6, clave
        for url in suyo["fuentes"] + [u for t in suyo["temas"] for u in t.get("fuentes", [])]:
            assert b.fuente_valida(url), (clave, url)
            # Material público: nada de cursos que piden una cuenta.
            assert not re.search(r"coursera|skillshop\.|linkedin\.com/learning|udemy|blueprint", url), url
        for t in suyo["temas"]:
            assert estudio.TEMA_ID.match(t["id"]) and t["id"].startswith(clave + "-"), t["id"]
            assert len(t["tema"]) <= 200
            ids.append(t["id"])
    assert len(ids) == len(set(ids))


def test_la_consigna_de_la_hora_de_estudio(estudio):
    temario = estudio.cargar_temario()
    primero = temario["agentes"]["ramiro"]["temas"][0]
    info = {"agente": "ramiro", "nombre": "Ramiro", "temas": [primero["id"]], "para_estudiar": [], "lecciones": 1}
    consigna = estudio.consigna(info, temario, [{"fecha": "2026-12-27", "tema": "WCAG", "tema_id": primero["id"]}])
    assert consigna["siguiente_del_temario"] == temario["agentes"]["ramiro"]["temas"][1]
    assert consigna["empezar_por"].startswith("Lo siguiente de tu temario")
    assert consigna["ya_estudio"][0]["tema"] == "WCAG" and consigna["area"] == "Calidad y accesibilidad"
    # Lo que dejó para estudiar va primero.
    pendiente = {**info, "para_estudiar": [{"id": 41, "tema": "Contraste de los gráficos", "texto": "…", "fuente": ""}]}
    assert estudio.consigna(pendiente, temario, [])["empezar_por"].startswith("Lo que dejaste para estudiar (#41")
    # Con el temario hecho, algo de su área que pasó en la semana.
    hecho = {**info, "temas": [t["id"] for t in temario["agentes"]["ramiro"]["temas"]]}
    assert estudio.consigna(hecho, temario, [])["siguiente_del_temario"] is None
    assert "tu temario ya está hecho" in estudio.consigna(hecho, temario, [])["empezar_por"]


def test_la_revision_sin_red_y_los_codigos_de_salida(estudio, tmp_path, capsys):
    buena = tmp_path / "leccion.json"
    buena.write_text(json.dumps(LECCION, ensure_ascii=False), encoding="utf-8")
    assert estudio.main(["revisar", str(buena)]) == 0
    mala = tmp_path / "mala.json"
    mala.write_text(json.dumps({**LECCION, "fuentes": []}), encoding="utf-8")
    assert estudio.main(["revisar", str(mala)]) == estudio.MAL
    # Guardar una lección mala no llega ni a entrar a la plataforma.
    assert estudio.main(["guardar", "ramiro", "--archivo", str(mala)]) == estudio.MAL
    assert "todavía no está para guardar" in capsys.readouterr().out
    assert estudio.main(["temario", "lucia"]) == 0


def test_lo_que_sabe_nunca_frena_a_la_rutina(estudio, monkeypatch, capsys):
    monkeypatch.delenv("VIP_EMAIL", raising=False)
    monkeypatch.delenv("VIP_CLAVE", raising=False)
    assert estudio.main(["lo-que-sabe", "bruno"]) == 0
    assert "Seguí sin eso" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Las rutinas leen lo que sabe cada uno antes de trabajar
# ---------------------------------------------------------------------------

def test_las_rutinas_leen_lo_que_sabe_cada_uno_y_la_hora_de_estudio_tiene_sus_pasos():
    rutinas = RAIZ / "docs" / "equipo-nocturno" / "rutinas"
    if not rutinas.exists():
        pytest.skip("sin docs/ (la imagen del servidor solo trae backend/)")
    for archivo in ("la-manana.md", "el-dia.md", "la-noche.md"):
        assert "estudio.py lo-que-sabe" in (rutinas / archivo).read_text(encoding="utf-8"), archivo
    assert "la-hora-de-estudio.md" in (rutinas / "README.md").read_text(encoding="utf-8")
    pasos = (rutinas / "la-hora-de-estudio.md").read_text(encoding="utf-8")
    assert "a-quien-le-toca" in pasos and "--rutina estudio --bolsa fija" in pasos
    assert "ANTHROPIC_API_KEY" not in pasos
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert "Nunca una cuenta" in skill and "Coursera" in skill and "Skillshop" in skill
    assert "lo-que-sabe" in (RAIZ / ".claude" / "skills" / "el-dia-del-escuadron" / "SKILL.md").read_text(encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "equipo_para_estudio", RAIZ / ".claude" / "skills" / "el-dia-del-escuadron" / "scripts" / "equipo.py")
    equipo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(equipo)
    assert "estudio" in equipo.RUTINAS
