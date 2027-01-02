"""El Escuadrón que aprende (Ivan, 30/12/2026): la hora de estudio, la biblioteca de lo aprendido y la memoria de cada
uno. Sin base y sin red (lo que necesita Postgres está en test_biblioteca_db.py):

- la lección: su clave (la misma el mismo día no se duplica), que cada una diga de dónde salió con un link https
  público, que nunca entre Clientes VIP y que el texto se arme y se vuelva a leer igual;
- lo que lee cada uno antes de trabajar: corto, con su memoria y lo último que estudió, con la fuente;
- a quién le toca la hora de estudio (Valentina, Ramiro y Lucía primero);
- la biblioteca, solo en el Drive de las lechuzas (31/12/2026; con la API de Drive falsa): un archivo por lección
  en la carpeta de cada uno y el índice para listarlas, la misma lección se pisa, se lee una vez y después de
  memoria, el índice roto o borrado se arma de nuevo con los archivos, y si el Drive no contesta se dice (nunca un
  500);
- en la oficina: las lecciones del Drive junto con lo de la base, por fecha;
- las rutas de las rutinas (la cuenta de agente, 503 si el Drive no contesta) y la memoria del oficio de los ocho;
- el skill: el script de la hora de estudio (revisa lo mismo que la plataforma) y el temario de cada uno;
- que las rutinas de la mañana, el día y la noche lean lo que sabe cada uno antes de trabajar.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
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
# La biblioteca en el Drive de las lechuzas (31/12/2026: solo ahí, nada en la base)
# ---------------------------------------------------------------------------

@pytest.fixture
def estante(monkeypatch):
    """La biblioteca con la API de Drive falsa: el servidor tiene el permiso y se conecta a ella."""
    de = b.drive_modulo()
    b.olvidar_estante()
    drive, api, _ = drive_de_prueba(tramo=256 * 1024)
    monkeypatch.setattr(de, "hay_drive", lambda env=None: True)
    monkeypatch.setattr(de.Drive, "conectar", classmethod(lambda cls, *a, **k: drive))
    yield drive, api
    b.olvidar_estante()


def _fila(agente, tema, dia="2026-12-29", ahora=AHORA, **extra):
    fila = b.fila_de_leccion(agente, {**LECCION, "tema": tema, "tema_id": None, **extra}, ahora)
    fila["clave"] = fila["clave"].replace("2026-12-29", dia)
    return fila


def _indice(api) -> dict:
    raiz = api.buscar(b.RAIZ_DRIVE)
    return json.loads(api.buscar(b.INDICE, raiz["id"])["datos"])


def _lecturas_del_indice(api) -> int:
    indice = api.buscar(b.INDICE, api.buscar(b.RAIZ_DRIVE)["id"])
    return sum(1 for m, u in api.pedidos if m == "GET" and u.endswith(f"/files/{indice['id']}"))


def test_el_nombre_en_el_drive_y_nada_que_suene_a_clientes():
    # Lo que no puede ir en un nombre de archivo (la barra, los dos puntos) se va.
    assert b.nombre_en_drive(_fila("ramiro", "WCAG 2.2: foco / teclado")) == "2026-12-29 · WCAG 2.2 foco teclado.md"
    con_clientes = b.nombre_en_drive(_fila("lucia", "Fidelidad de los clientes en redes"))
    assert re.fullmatch(r"2026-12-29 · lección [0-9a-f]{8}\.md", con_clientes)
    contenido = b.contenido_en_drive(_fila("ramiro", "WCAG 2.2"))
    assert contenido.startswith("# WCAG 2.2\n\nRamiro · Hora de estudio · 29/12/2026\n\n") and FUENTE["url"] in contenido


def test_el_archivo_de_la_leccion_alcanza_para_volver_a_armarla():
    fila = _fila("valentina", "IPC del INE", origen="investigacion")
    archivo = {"id": "x1", "name": b.nombre_en_drive(fila), "appProperties": b.propiedades_de(fila),
               "modifiedTime": "2026-12-31T12:00:00Z"}
    e = b.entrada_de_archivo(archivo, b.contenido_en_drive(fila).encode("utf-8"))
    assert (e["clave"], e["titulo"], e["texto"], e["url"], e["autores"], e["estado"]) == (
        fila["clave"], fila["titulo"], fila["texto"], fila["url"], "valentina", "investigacion")
    assert e["fecha"] == "2026-12-29T18:00:00+00:00" and e["archivo"] == "x1"
    # Lo que no es una lección de la biblioteca (o no tiene su clave) no entra.
    assert b.entrada_de_archivo({"id": "x2", "appProperties": {}}, b"# Otra cosa") is None
    assert b.entrada_de_archivo({"id": "x3", "appProperties": {"biblioteca": "leccion", "clave": "pr:1"}}, b"") is None
    # Las propiedades de Drive tienen tope: 124 bytes cada una (clave y valor).
    larga = _fila("valentina", "x" * 200)
    assert all(len(k.encode()) + len(v.encode()) <= 124 for k, v in b.propiedades_de(larga).items())


def test_el_indice_se_lee_se_ordena_y_se_filtra():
    assert b.leer_indice(None) == b.leer_indice(b"") == b.indice_vacio()
    for roto in (b"{no es json", b"[]", b'{"lecciones": 3}'):
        with pytest.raises(ValueError):
            b.leer_indice(roto)
    vieja = b.entrada_de(_fila("ramiro", "Foco", ahora=AHORA - timedelta(days=3)), "a1", "n1")
    nueva = b.entrada_de(_fila("valentina", "IPC", ahora=AHORA), "a2", "n2")
    indice = b.con_lecciones(b.indice_vacio(), [vieja, nueva], AHORA)
    assert [e["clave"] for e in indice["lecciones"]] == [nueva["clave"], vieja["clave"]]
    # Ida y vuelta; lo que no es una lección se deja afuera.
    crudo = json.loads(b.indice_en_bytes(indice))
    crudo["lecciones"].append({"clave": "pr:12", "titulo": "otra cosa"})
    assert b.leer_indice(json.dumps(crudo).encode())["lecciones"] == indice["lecciones"]
    # La misma clave se pisa.
    corregida = {**vieja, "titulo": "Foco (corregida)"}
    assert [e["titulo"] for e in b.con_lecciones(indice, [corregida])["lecciones"]] == ["IPC", "Foco (corregida)"]
    # Filtrar: de quién y qué dice (sin mayúsculas, en el tema o en el texto).
    assert b.filtrar(indice["lecciones"], agente="ramiro") == [vieja]
    assert b.filtrar(indice["lecciones"], q="  PIZARRA,   el pie ") == [nueva, vieja]
    assert b.filtrar(indice["lecciones"], q="no aparece en ninguna") == []
    assert b.filtrar(indice["lecciones"], agente="clara", q="pizarra") == []


def test_la_semana_sale_del_indice(monkeypatch):
    lunes = date(2026, 12, 28)
    estudio = b.entrada_de(_fila("ramiro", "Foco", ahora=datetime(2026, 12, 29, 15, tzinfo=timezone.utc)))
    vieja = b.entrada_de(_fila("ramiro", "Contraste", dia="2026-12-20",
                               ahora=datetime(2026, 12, 20, 15, tzinfo=timezone.utc)))
    investigo = b.entrada_de(_fila("valentina", "IPC", origen="investigacion"))
    pendiente = SimpleNamespace(id=41, agente="ramiro", tema="Contraste de gráficos", texto="No supe.", fuente="")
    semana = {a["agente"]: a for a in b.semana_de([estudio, vieja, investigo], [pendiente], lunes)}
    assert (semana["ramiro"]["lecciones"], semana["ramiro"]["estudios_semana"]) == (2, 1)
    assert semana["ramiro"]["ultima"] == "2026-12-29" and semana["ramiro"]["para_estudiar"][0]["id"] == 41
    assert (semana["valentina"]["lecciones"], semana["valentina"]["estudios_semana"]) == (1, 0)
    assert semana["clara"] == {"agente": "clara", "nombre": "Clara", "lecciones": 0, "estudios_semana": 0,
                               "ultima": None, "temas": [], "para_estudiar": []}
    assert [a["agente"] for a in b.turnos(list(semana.values()))][:2] == ["valentina", "lucia"]


def test_guardar_escribe_la_leccion_y_el_indice_y_la_misma_se_pisa(estante):
    drive, api = estante
    foco = _fila("ramiro", "Foco")
    r = b.guardar_en(drive, [foco])
    assert (r["estado"], r["guardadas"], r["archivos"]) == ("guardada", 1, ["2026-12-29 · Foco.md"])
    raiz = api.buscar(b.RAIZ_DRIVE)
    ramiro = api.buscar("Ramiro", raiz["id"])
    archivo = api.hijos(ramiro["id"], carpeta=False)[0]
    assert archivo["mimeType"] == b.MARKDOWN and r["carpeta"].endswith(raiz["id"])
    assert archivo["datos"].decode("utf-8").startswith("# Foco\n\nRamiro · Hora de estudio · 29/12/2026\n\n")
    assert archivo["appProperties"] == {"biblioteca": "leccion", "clave": foco["clave"], "estado": "estudio",
                                        "fecha": "2026-12-29T18:00:00+00:00"}
    # El índice, en la raíz: la lección entera y el id de su archivo.
    (en_el_indice,) = _indice(api)["lecciones"]
    assert (en_el_indice["clave"], en_el_indice["archivo"], en_el_indice["texto"]) == (
        foco["clave"], archivo["id"], foco["texto"])
    # Nada se comparte con nadie: la ve solo la casilla del Escuadrón.
    assert not raiz["permisos"] and not ramiro["permisos"]
    # La rutina se corta y la vuelve a mandar corregida: el mismo archivo (el mismo link), una sola en el índice.
    corregida = _fila("ramiro", "Foco", resumen="La versión corregida: el foco nunca queda tapado por el pie fijo.")
    b.guardar_en(drive, [corregida])
    assert [f["id"] for f in api.hijos(ramiro["id"], carpeta=False)] == [archivo["id"]]
    assert "La versión corregida" in archivo["datos"].decode("utf-8")
    assert [e["clave"] for e in _indice(api)["lecciones"]] == [foco["clave"]]
    # Con el mismo tema_id y otro título: el mismo archivo, con el nombre nuevo.
    con_id = b.fila_de_leccion("ramiro", LECCION, AHORA)
    b.guardar_en(drive, [con_id])
    b.guardar_en(drive, [b.fila_de_leccion("ramiro", {**LECCION, "tema": "WCAG 2.2: el foco, otra vez"}, AHORA)])
    nombres = sorted(f["name"] for f in api.hijos(ramiro["id"], carpeta=False))
    assert nombres == ["2026-12-29 · Foco.md", "2026-12-29 · WCAG 2.2 el foco, otra vez.md"]
    # Otra de Valentina, más nueva: va primero en el índice.
    b.guardar_en(drive, [_fila("valentina", "IPC del INE", ahora=AHORA + timedelta(hours=1))])
    assert [e["autores"] for e in _indice(api)["lecciones"]] == ["valentina", "ramiro", "ramiro"]
    assert len(api.hijos(raiz["id"], carpeta=True)) == 2


def test_la_copia_de_antes_se_aprovecha_y_otra_leccion_no_se_pisa(estante):
    drive, api = estante
    raiz = api.crear(b.RAIZ_DRIVE, carpeta=True)
    clara = api.crear("Clara", raiz, carpeta=True)
    # La copia que dejó el PR #320 (sin propiedades) y otra lección distinta con el mismo nombre.
    vieja = api.crear("2026-12-29 · Lenguaje claro.md", clara, datos=b"# Lenguaje claro\n\nviejo", tipo=b.MARKDOWN)
    b.guardar_en(drive, [_fila("clara", "Lenguaje claro")])
    assert [f["id"] for f in api.hijos(clara, carpeta=False)] == [vieja]
    assert api.archivos[vieja]["appProperties"]["clave"].startswith("leccion:clara:2026-12-29:")
    otra = _fila("clara", "Lenguaje claro")
    otra["clave"] = "leccion:clara:2026-12-29:otro-tema"
    b.guardar_en(drive, [otra])
    assert len(api.hijos(clara, carpeta=False)) == 2 and len(_indice(api)["lecciones"]) == 2


def test_se_lee_una_vez_y_despues_de_memoria(estante):
    drive, api = estante
    b.guardar_en(drive, [_fila("ramiro", "Foco")])
    b.olvidar_estante()          # como un servidor recién prendido
    drive._token = None
    antes = len(api.pedidos)

    async def prueba():
        # Diez pedidos juntos: el Drive se lee una sola vez.
        listas = await asyncio.gather(*(b.lecciones_del_drive() for _ in range(10)))
        assert all(len(l) == 1 for l in listas)
        pedidos = len(api.pedidos) - antes
        # Después, de memoria: ni un pedido más.
        for _ in range(50):
            await b.lecciones_del_drive()
        assert len(api.pedidos) - antes == pedidos
        # Pasado CACHE_S: la de memoria al toque y, de fondo, se lee de nuevo.
        b._estante["leido"] -= b.CACHE_S + 1
        assert len(await b.lecciones_del_drive()) == 1
        await b._estante["tarea"]
        assert _lecturas_del_indice(api) == 2
        return pedidos

    # El permiso, la carpeta, el índice y lo que tiene: 4 pedidos la primera vez.
    assert asyncio.run(prueba()) == 4
    # Lo que se guarda queda en memoria sin volver a leer el índice.
    b.guardar_en(drive, [_fila("valentina", "IPC")])
    leidas = _lecturas_del_indice(api)
    assert len(asyncio.run(b.lecciones_del_drive())) == 2 and _lecturas_del_indice(api) == leidas
    assert asyncio.run(b.cuantas_ahora()) == 2


def test_una_lectura_vieja_no_pisa_lo_que_se_acaba_de_guardar(estante, monkeypatch):
    drive, api = estante
    b.guardar_en(drive, [_fila("ramiro", "Foco")])
    original = b._bajar
    vueltas = []

    def bajar_y_mientras_tanto_guardar(d, crear=False):
        sale = original(d, crear)
        if not vueltas:            # la lectura bajó el índice viejo y, antes de terminar, alguien guarda otra
            vueltas.append(1)
            b.guardar_en(drive, [_fila("valentina", "IPC")])
        return sale

    monkeypatch.setattr(b, "_bajar", bajar_y_mientras_tanto_guardar)
    assert len(b._leer_del_drive()["lecciones"]) == 1      # lo que bajó esa lectura
    assert len(b._estante["indice"]["lecciones"]) == 2     # pero en memoria queda lo guardado


def test_si_el_drive_no_contesta_se_dice_y_nunca_un_500(estante, monkeypatch):
    drive, api = estante
    b.guardar_en(drive, [_fila("ramiro", "Foco")])
    b.olvidar_estante()
    api.caido = True
    with pytest.raises(b.SinBiblioteca) as e:
        asyncio.run(b.lecciones_del_drive())
    assert str(e.value).startswith(b.NO_CONTESTA)
    # Sin esperar (para contar en la oficina), nada y sin error.
    assert asyncio.run(b.lecciones_del_drive(esperar=False)) is None and asyncio.run(b.cuantas_ahora()) == 0
    # Guardar tampoco: la lección no queda en ningún lado, y el motivo nunca dice un secreto.
    with pytest.raises(b.SinBiblioteca) as e:
        asyncio.run(b.guardar_leccion("ramiro", LECCION))
    assert e.value.motivo == "ConnectionError" and "secreto" not in str(e.value) and "permiso" not in str(e.value)
    # Acaba de no contestar: el siguiente no lo espera (se dice al toque) y se prueba de nuevo de fondo.
    de_fondo, original = [], b._leer_de_fondo
    monkeypatch.setattr(b, "_leer_de_fondo", lambda: de_fondo.append(1))
    pedidos = len(api.pedidos)
    with pytest.raises(b.SinBiblioteca, match="hace un rato"):
        asyncio.run(b.lecciones_del_drive())
    assert len(api.pedidos) == pedidos and de_fondo == [1]
    monkeypatch.setattr(b, "_leer_de_fondo", original)
    # Cuando vuelve, la lectura de fondo lo deja en memoria. Si después no contesta, se muestra lo de antes.
    api.caido = False
    b._leer_del_drive()
    assert len(asyncio.run(b.lecciones_del_drive())) == 1
    api.caido = True
    b._estante["leido"] -= b.VIEJO_S + 1
    assert len(asyncio.run(b.lecciones_del_drive())) == 1
    # Sin el permiso del Drive en el servidor.
    b.olvidar_estante()
    monkeypatch.setattr(b.drive_modulo(), "hay_drive", lambda env=None: False)
    with pytest.raises(b.SinBiblioteca, match="permiso del Drive"):
        asyncio.run(b.lecciones_del_drive())
    with pytest.raises(b.SinBiblioteca, match="permiso del Drive"):
        asyncio.run(b.guardar_leccion("ramiro", LECCION))


def test_si_el_drive_tarda_no_hace_esperar_de_mas(estante, monkeypatch):
    drive, api = estante
    api.latencia = 0.3
    monkeypatch.setattr(b, "PLAZO_LECTURA_S", 0.05)
    with pytest.raises(b.SinBiblioteca, match="tardó"):
        asyncio.run(b.lecciones_del_drive())


def test_el_indice_roto_o_borrado_se_arma_de_nuevo_con_los_archivos(estante):
    drive, api = estante
    foco, ipc = _fila("ramiro", "Foco"), _fila("valentina", "IPC del INE", origen="investigacion")
    b.guardar_en(drive, [foco, ipc])
    indice = api.buscar(b.INDICE, api.buscar(b.RAIZ_DRIVE)["id"])
    # Roto: leer dice que no contesta (y no inventa una biblioteca vacía)...
    indice["datos"] = b"{esto no es json"
    b.olvidar_estante()
    with pytest.raises(b.SinBiblioteca, match="roto"):
        asyncio.run(b.lecciones_del_drive())
    # ...y guardar lo arma de nuevo con los archivos antes de sumar la nueva.
    b.guardar_en(drive, [_fila("clara", "Lenguaje claro")])
    assert {e["autores"] for e in _indice(api)["lecciones"]} == {"ramiro", "valentina", "clara"}
    # Borrado: reindexar lo vuelve a armar, con todo lo de cada lección.
    api._borrar(api.buscar(b.INDICE, api.buscar(b.RAIZ_DRIVE)["id"])["id"])
    r = asyncio.run(b.reindexar())
    assert (r["estado"], r["lecciones"]) == ("reindexada", 3)
    por_clave = {e["clave"]: e for e in _indice(api)["lecciones"]}
    assert (por_clave[ipc["clave"]]["texto"], por_clave[ipc["clave"]]["estado"]) == (ipc["texto"], "investigacion")
    assert por_clave[foco["clave"]]["url"] == FUENTE["url"]
    assert len(asyncio.run(b.lecciones("ramiro"))) == 1


def test_lo_que_sabe_sigue_aunque_el_drive_no_conteste():
    hoy = date(2026, 12, 30)
    texto = b.texto_lo_que_sabe("Ramiro", [_nota("Foco", "Probar el foco.")], [], [], 0, hoy, sin_biblioteca=True)
    assert "La biblioteca del Drive no contesta ahora" in texto and "Todavía no tiene nada anotado" not in texto
    solo = b.texto_lo_que_sabe("Ramiro", [], [], [], 0, hoy, sin_biblioteca=True)
    assert "no contesta" in solo and "Todavía no tiene nada anotado" not in solo


def test_el_script_que_pasa_las_lecciones_de_la_base_al_drive(estante, capsys):
    spec = importlib.util.spec_from_file_location("lecciones_al_drive", RAIZ / "backend" / "scripts" / "lecciones_al_drive.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    drive, api = estante
    # Las filas viejas de la base: las que no son de una lección o de alguien del Escuadrón no se pasan.
    buena = {**_fila("ramiro", "Foco"), "autores": "", "estado": ""}
    buenas, malas = script.separar([buena, {"clave": "pr:12", "autores": "bruno"},
                                    {"clave": "leccion:dona:2026-12-30:x", "autores": "dona"}], b)
    assert [f["autores"] for f in buenas] == ["ramiro"] and buenas[0]["estado"] == "estudio" and len(malas) == 2
    # Lo pasado con el mismo código que el servidor: se ve como cualquier otra lección.
    b.guardar_en(drive, buenas)
    assert [e["clave"] for e in asyncio.run(b.lecciones("ramiro"))] == [buena["clave"]]
    # Borrar de la base va solo después de copiar; medir solo lee.
    assert asyncio.run(script.main(["--borrar-de-la-base"])) == 2
    pedidos = len(api.pedidos)
    assert script.medir(drive, b, veces=2) == 0
    assert "El índice: 1 lecciones" in capsys.readouterr().out
    assert all(m == "GET" or u == de_drive().TOKEN_URL for m, u in api.pedidos[pedidos:])


def de_drive():
    return b.drive_modulo()


# ---------------------------------------------------------------------------
# En la oficina: las lecciones del Drive junto con lo de la base
# ---------------------------------------------------------------------------

def test_la_leccion_en_el_archivo_y_la_mezcla_con_lo_de_la_base():
    from app.services import escuadron_archivo as ea

    fila = _fila("ramiro", "Foco")
    item = ea.item_de_leccion(b.entrada_de(fila, "a1", "n1"), con_texto=True)
    assert (item["tipo"], item["autores"], item["estado"], item["pr"], item["url"]) == (
        "leccion", ["ramiro"], "estudio", None, FUENTE["url"])
    assert item["fecha"] == "2026-12-29T18:00:00+00:00" and item["texto"] == fila["texto"]
    assert item["resumen"].startswith("Con WCAG 2.2") and "texto" not in ea.item_de_leccion(b.entrada_de(fila))

    def hora(h):
        return datetime(2026, 12, 29, h, tzinfo=timezone.utc)

    base = [(9, hora(20)), (8, hora(18)), (7, hora(18)), (6, hora(10)), (5, hora(9))]
    lecciones = [b.entrada_de(_fila("ramiro", f"L{h}", ahora=hora(h))) for h in (19, 11, 8)]
    una = ea.mezclar(base[:2], lecciones, 1, por_pagina=2)
    assert [(c, x if c == "base" else x["titulo"]) for c, x in una] == [("base", 9), ("leccion", "L19")]
    dos = ea.mezclar(base[:4], lecciones, 2, por_pagina=2)
    assert [(c, x if c == "base" else x["titulo"]) for c, x in dos] == [("base", 8), ("base", 7)]
    todo = ea.mezclar(base, lecciones, 1, por_pagina=20)
    assert [x if c == "base" else x["titulo"] for c, x in todo] == [9, "L19", 8, 7, "L11", 6, 5, "L8"]
    # Sin fecha primero (como la base); una página más allá del final, vacía.
    assert ea.mezclar([(3, None)], lecciones, 1, por_pagina=1) == [("base", 3)]
    assert ea.mezclar(base, lecciones, 5, por_pagina=2) == []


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

    estado = {"usuario": _usuario("escuadron.contar"), "guardadas": [], "caido": False}

    class Base:
        async def execute(self, _consulta):
            return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: []), rowcount=0)

        async def commit(self):
            pass

    async def base():
        yield Base()

    def si_anda():
        if estado["caido"]:
            raise b.SinBiblioteca("ConnectionError")

    async def guardar(agente, cuerpo, ahora=None):
        fila = b.fila_de_leccion(agente, cuerpo, AHORA)
        si_anda()
        estado["guardadas"] = [f for f in estado["guardadas"] if f["clave"] != fila["clave"]] + [fila]
        return fila, {"estado": "guardada", "guardadas": 1, "archivos": [b.nombre_en_drive(fila)],
                      "carpeta": "https://drive.google.com/drive/folders/raiz"}

    async def lecciones(agente=None, limite=50):
        si_anda()
        return [b.entrada_de(f) for f in estado["guardadas"] if agente in (None, f["autores"])][:limite]

    async def lo_que_sabe(agente, hoy=None):
        return {"agente": agente, "texto": f"LO QUE SABE {agente.upper()}"}

    async def semana(desde):
        si_anda()
        estado["desde"] = desde
        return [{"agente": c, "nombre": i.nombre, "estudios_semana": int(c == "valentina")}
                for c, i in escuadron.POR_CLAVE.items()]

    async def reindexar():
        si_anda()
        return {"estado": "reindexada", "lecciones": len(estado["guardadas"])}

    async def sin_notas(plazo=None):
        return []

    from app.services import memoria_agentes

    # La memoria, del Drive desde el 01/01/2027 (vacía acá: lo del Drive se prueba en test_memoria_agentes.py).
    monkeypatch.setattr(memoria_agentes, "leer", sin_notas)
    monkeypatch.setattr(b, "guardar_leccion", guardar)
    monkeypatch.setattr(b, "lecciones", lecciones)
    monkeypatch.setattr(b, "lo_que_sabe", lo_que_sabe)
    monkeypatch.setattr(b, "semana", semana)
    monkeypatch.setattr(b, "reindexar", reindexar)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    return TestClient(app), estado


def test_la_rutina_guarda_una_leccion_en_el_drive(cliente):
    c, estado = cliente
    r = c.post("/agentes/ramiro/lecciones", json=LECCION)
    assert r.status_code == 201, r.text
    datos = r.json()
    assert datos["clave"] == "leccion:ramiro:2026-12-29:ramiro-wcag-22-novedades" and datos["sitio"] == "w3.org"
    assert datos["drive"]["estado"] == "guardada" and datos["drive"]["archivos"][0].endswith(".md")
    # Reintentar el mismo día: se pisa.
    assert c.post("/agentes/ramiro/lecciones", json=LECCION).status_code == 201 and len(estado["guardadas"]) == 1
    assert c.get("/agentes/ramiro/lecciones").json()[0]["tema"] == LECCION["tema"]
    assert c.get("/agentes/valentina/lecciones").json() == []


def test_si_el_drive_no_contesta_las_rutas_dicen_503(cliente):
    c, estado = cliente
    estado["caido"] = True
    for metodo, ruta, cuerpo in (("post", "/agentes/ramiro/lecciones", LECCION), ("get", "/agentes/ramiro/lecciones", None),
                                 ("get", "/agentes/biblioteca/semana", None), ("post", "/agentes/biblioteca/reindexar", None)):
        r = getattr(c, metodo)(ruta, **({"json": cuerpo} if cuerpo else {}))
        assert r.status_code == 503, ruta
        assert r.json()["detail"].startswith("La biblioteca del Drive no contesta ahora") and "(ConnectionError)" in r.json()["detail"]
    # Guardar dice que se puede volver a mandar sin duplicarla.
    assert "se pisa, no se duplica" in c.post("/agentes/ramiro/lecciones", json=LECCION).json()["detail"]
    assert estado["guardadas"] == []
    # Lo que no sirve sigue siendo 422 (se revisa antes de ir al Drive).
    assert c.post("/agentes/ramiro/lecciones", json={**LECCION, "fuentes": [{"titulo": "x", "url": "http://a.com/b"}]}
                  ).status_code == 422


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
    assert estado["guardadas"] == []


def test_lo_que_sabe_y_a_quien_le_toca(cliente):
    c, estado = cliente
    assert c.get("/agentes/martina/lo-que-sabe").json()["texto"] == "LO QUE SABE MARTINA"
    assert c.get("/agentes/dona_tina/lo-que-sabe").status_code == 404
    assert c.post("/agentes/dona_tina/lecciones", json=LECCION).status_code == 404
    assert c.get("/agentes/dona_tina/lecciones").status_code == 404
    semana = c.get("/agentes/biblioteca/semana", params={"desde": "2026-12-28"}).json()
    assert semana["desde"] == "2026-12-28" and semana["le_toca"][0] == "ramiro"   # Valentina ya estudió
    assert "valentina" not in semana["le_toca"] and len(semana["le_toca"]) == 7
    # Sin `desde`, el lunes de esta semana en Montevideo.
    c.get("/agentes/biblioteca/semana")
    assert estado["desde"].weekday() == 0
    assert c.post("/agentes/biblioteca/reindexar").json()["estado"] == "reindexada"
    # La ruta de antes (subir al Drive lo que faltaba de la base) ya no existe.
    assert c.post("/agentes/biblioteca/al-drive").status_code in (404, 405)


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
                         ("get", "/agentes/biblioteca/semana"), ("post", "/agentes/biblioteca/reindexar")):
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
