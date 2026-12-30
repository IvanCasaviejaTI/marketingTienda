"""La prueba de la mañana (skill prueba-de-punta-a-punta, 22/12/2026): lo que se puede probar sin producción ni navegador.

- El registro de pasos: los del día (la IA rota de lunes a jueves), las dependencias, lo que pide cada uno y que cada
  fase entre en su tiempo (el Bash de la rutina corta a los 10 minutos).
- Los resguardos de producción: la cuenta con un solo permiso de más no corre; en el login, el primer 401 corta sin
  reintentar, tampoco desde otra fase u otro proceso (al quinto error la cuenta se bloquea); una cuenta que pide
  cambiar la clave corta con el motivo.
- La red: una conexión cortada o un tope de tiempo vuelven como «no contestó» (status 0), no como una excepción que
  dejaría la función en gris; un stream que se corta devuelve lo que llegó.
- Nada da «anda» sin comprobarlo: las campañas, la retención de cenefas, Lucía con las columnas y la mecánica,
  «Solo este producto», «Comparar con Tienda», las respuestas de la IA («No pude…»), los 4xx de las pantallas y las
  pantallas de superusuario.
- Nunca se imprime un pase, una clave ni un mail (tapar).
- Cómo se juntan los resultados de dos pasos y de dos fases, lo que se cortó, las tandas de capturas y el informe.
"""
import datetime as dt
import http.server
import importlib.util
import io
import json
import pathlib
import socket
import sys
import threading

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS = RAIZ / ".claude" / "skills" / "prueba-de-punta-a-punta" / "scripts"
if not SCRIPTS.exists():
    pytest.skip("sin el skill prueba-de-punta-a-punta (la imagen del servidor solo trae backend/)", allow_module_level=True)
sys.path.insert(0, str(SCRIPTS))


def _cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre, SCRIPTS / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo
    spec.loader.exec_module(modulo)
    return modulo


R = _cargar("registro")
PL = _cargar("plataforma")
P = _cargar("pasos")
H = _cargar("humo")
S = _cargar("salud")
LUNES = dt.date(2026, 12, 21)
MAPA = json.loads((RAIZ / "backend" / "app" / "data" / "mapa_de_pruebas.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _marcas_aparte(tmp_path, monkeypatch):
    """La marca de un login que falló va a una carpeta de la prueba, nunca a la temporal de la máquina."""
    monkeypatch.setenv("ESCUADRON_MARCAS_DIR", str(tmp_path / "marcas"))
    (tmp_path / "marcas").mkdir()


# --------------------------------------------------------------------------- el registro

def test_los_pasos_del_dia_y_la_ia_que_rota():
    martes = [p.id for p in R.pasos_del_dia(LUNES + dt.timedelta(days=1))]
    assert "rrss-planilla" in martes and "rrss-mailing" in martes and "ia-martes" in martes
    assert "ia-lunes" not in martes and "ia-jueves" not in martes
    # «Solo este producto» y «Comparar con Tienda» se usan todos los días: se prueban todos los días.
    assert "solo-este" in martes
    jueves = [p.id for p in R.pasos_del_dia(LUNES + dt.timedelta(days=3))]
    assert "ia-jueves" in jueves
    assert [p.id for p in R.pasos_del_dia(LUNES, fase="preparar")] == ["servidor", "entrar"]
    assert R.pasos_del_dia(LUNES + dt.timedelta(days=5)) == []  # sábado: no hay prueba
    with pytest.raises(ValueError):
        R.pasos_del_dia(LUNES, solo=("inventado",))


def test_cada_fase_entra_en_su_tiempo():
    """El Bash de la rutina corta a los 10 minutos: la suma de los topes de los pasos de cada fase (más entrar de
    nuevo, en las que no son la primera) no pasa de 8, cualquier día. Y todos los pasos están en alguna fase."""
    for dia in range(5):
        for fase in R.FASES:
            tope = R.tope_de_la_fase(fase, dia) + (0 if fase == "preparar" else H.CONECTAR_S)
            assert tope <= R.TOPE_DE_UNA_FASE_S, (R.DIAS[dia], fase, tope)
    assert {p.fase for p in R.PASOS} <= set(R.FASES)
    assert R.TOPE_DE_UNA_FASE_S < H.GUARDIAN_S < 600


def test_las_dependencias_se_suman_y_ordenan():
    solo_rrss = [R.paso("rrss-planilla")]
    assert [p.id for p in H.con_dependencias(solo_rrss)] == ["servidor", "entrar", "rrss-planilla"]
    todos = R.orden_con_dependencias(list(reversed(R.PASOS)))
    ids = [p.id for p in todos]
    for p in todos:
        for d in p.depende:
            assert ids.index(d) < ids.index(p.id)


def test_cada_paso_tiene_su_implementacion():
    assert set(P.PASOS) | {"publicar"} == set(R.POR_ID)


def test_la_cuenta_con_un_solo_permiso_de_mas_no_corre():
    assert R.permisos_de_mas(R.PERMISOS_DE_LA_CUENTA) == []
    # Ya no es una lista negra: cualquier permiso que no esté en la lista frena la prueba.
    assert R.permisos_de_mas(list(R.PERMISOS_DE_LA_CUENTA) + ["calendario.tareas", "cenefas.diccionario",
                                                              "ai.triada", "platform.admin"]) == [
        "ai.triada", "calendario.tareas", "cenefas.diccionario", "platform.admin"]
    assert R.permisos_de_mas([], superusuario=True) == ["superusuario"]
    assert "cenefas.diccionario" not in R.PERMISOS_DE_LA_CUENTA
    assert R.falta_para(R.paso("rrss-planilla"), {"rrss.view"}) == ["rrss.validate"]


# --------------------------------------------------------------------------- la API

def test_tapar_saca_pases_claves_y_mails():
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.abcdefghijklmnop"
    texto = (f'Authorization: Bearer {jwt} {{"password": "Clave-Secreta-9"}} de ivan@ejemplo.test '
             "con la clave Clave-Secreta-9")
    limpio = PL.tapar(texto, secretos=("Clave-Secreta-9",))
    assert jwt not in limpio and "Clave-Secreta-9" not in limpio and "ivan@ejemplo.test" not in limpio
    assert "«mail»" in limpio and "«pase»" in limpio


class _Falsa(PL.Plataforma):
    def __init__(self, respuestas):
        super().__init__("http://x/api/v1", "pruebas@ejemplo.test", "Clave-1")
        self.respuestas = list(respuestas)
        self.pedidos = []

    def _hacer(self, metodo, url, cuerpo, tipo, timeout, con_pase=True):
        self.pedidos.append((metodo, url.replace(self.api, "")))
        return self.respuestas.pop(0)


def test_el_primer_401_del_login_corta_sin_reintentar():
    pl = _Falsa([PL.Respuesta(401, {"detail": "Email o contraseña incorrectos"})])
    with pytest.raises(PL.EntradaFallida) as e:
        pl.entrar()
    assert pl.pedidos == [("POST", "/auth/login")]  # uno solo: nunca insiste con la clave
    assert "pruebas@ejemplo.test" not in str(e.value)


def test_un_login_que_fallo_no_se_reintenta_desde_otra_fase_ni_desde_otro_proceso():
    """Cada fase es un proceso aparte (y salud.py otro): la marca del login fallido vale para todos."""
    with pytest.raises(PL.EntradaFallida):
        _Falsa([PL.Respuesta(401, {"detail": "no"})]).entrar()
    otra_fase = _Falsa([PL.Respuesta(200, {"access_token": "a"})])
    with pytest.raises(PL.EntradaFallida) as e:
        otra_fase.entrar()
    assert otra_fase.pedidos == [] and "no se vuelve a intentar" in str(e.value)
    # Con otra clave (la corrigieron en la rutina) sí se intenta.
    nueva = _Falsa([PL.Respuesta(200, {"access_token": "a", "refresh_token": "r"}),
                    PL.Respuesta(200, {"id": 1, "permissions": []})])
    nueva.clave = "Clave-2"
    assert nueva.entrar() == {"id": 1, "permissions": []}
    # Y la marca no guarda la clave.
    marcas = list(pathlib.Path(otra_fase.marcas).glob("*.json"))
    assert marcas and all("Clave-1" not in m.read_text(encoding="utf-8") for m in marcas)
    # Al otro día se vuelve a intentar una vez.
    assert otra_fase.ya_fallo(dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=21)) is None


def test_sin_cuenta_no_intenta_entrar():
    pl = PL.Plataforma("http://x/api/v1", "", "")
    with pytest.raises(PL.SinCuenta):
        pl.entrar()


def test_una_cuenta_que_pide_cambiar_la_clave_corta():
    pl = _Falsa([PL.Respuesta(200, {"access_token": "a", "refresh_token": "r"}),
                 PL.Respuesta(200, {"id": 1, "permissions": [], "must_change_password": True})])
    with pytest.raises(PL.CuentaNoAutomatica):
        pl.entrar()
    pl = _Falsa([PL.Respuesta(403, {"detail": "PASSWORD_CHANGE_REQUIRED"})])
    pl.pase = "a"
    with pytest.raises(PL.CuentaNoAutomatica):
        pl.get("/escuadron/salud")


def test_un_pase_vencido_se_renueva_una_vez():
    pl = _Falsa([PL.Respuesta(401, {"detail": "Invalid token"}),
                 PL.Respuesta(200, {"access_token": "nuevo", "refresh_token": "r2"}),
                 PL.Respuesta(200, {"ok": True})])
    pl.pase, pl.renovacion = "viejo", "r1"
    r = pl.get("/guia")
    assert r.ok and pl.pase == "nuevo"
    assert [x[1] for x in pl.pedidos] == ["/guia", "/auth/refresh", "/guia"]


def test_multipart_y_sse():
    cuerpo, tipo = PL.multipart({"orden": "0"}, [("archivo", 'yer"ba.png', b"\x89PNG", "image/png")])
    assert tipo.startswith("multipart/form-data; boundary=")
    assert b'name="orden"' in cuerpo and b'filename="yerba.png"' in cuerpo and b"\x89PNG" in cuerpo
    eventos = PL.eventos_sse([": keep-alive", 'data: {"cadena": "Ta-Ta", "items": [1]}', "data: roto",
                              'data: {"done": true}'])
    assert eventos == [{"cadena": "Ta-Ta", "items": [1]}, {"done": True}]


# --------------------------------------------------------------------------- la red

class _Lento(http.server.BaseHTTPRequestHandler):
    """Un servidor que contesta el principio de un stream y se queda callado (como la IA colgada)."""

    def do_GET(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b'data: {"cadena": "Ta-Ta", "items": [{"nombre": "Leche"}]}\n\n')
        self.wfile.flush()
        threading.Event().wait(5)

    do_POST = do_GET  # noqa: N815

    def log_message(self, *a):
        pass


@pytest.fixture
def servidor_lento():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Lento)
    s.daemon_threads = True
    hilo = threading.Thread(target=s.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{s.server_address[1]}/api/v1"
    s.shutdown()
    s.server_close()


def test_un_tope_de_tiempo_es_no_contesto_y_no_una_excepcion(servidor_lento):
    pl = PL.Plataforma(servidor_lento, "a@b.c", "x")
    r = pl.post("/rrss/validaciones", json_={}, timeout=1)
    assert r.status == 0 and not r.ok and "no contestó en 1 s" in r.que_paso()


def test_una_conexion_rechazada_es_no_se_pudo_conectar():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]  # cerrado al salir: nadie escucha ahí
    r = PL.Plataforma(f"http://127.0.0.1:{puerto}/api/v1", "a@b.c", "x").get("/guia", timeout=3)
    assert r.status == 0 and "no se pudo conectar" in r.que_paso()


def test_un_stream_que_se_corta_devuelve_lo_que_llego(servidor_lento):
    eventos, status, ms, red = PL.Plataforma(servidor_lento, "a@b.c", "x").stream("/precios/buscar-vivo-stream",
                                                                                  {"q": "leche"}, timeout=1)
    assert status == 0 and red and eventos == [{"cadena": "Ta-Ta", "items": [{"nombre": "Leche"}]}]


def test_el_tope_del_paso_corta_los_pedidos():
    pl = _Falsa([])
    pl.limite = 0.0  # ya pasó
    r = PL.Plataforma._hacer(pl, "GET", "http://x/api/v1/guia", None, None, 30)
    assert r.status == 0 and "tope" in r.que_paso()


# --------------------------------------------------------------------------- nada da «anda» sin comprobarlo

def test_las_campanas_se_miran_del_dia_habil_que_ya_tenia_que_terminar():
    uy = dt.timezone(dt.timedelta(hours=-3))
    # Martes 6:40: la de hoy todavía no arrancó (corre 7:30): se mira la del lunes.
    assert P.que_corrida_de_campanas_mirar(dt.datetime(2026, 12, 22, 6, 40, tzinfo=uy)) == (dt.date(2026, 12, 21), False)
    # Lunes 6:40: la del viernes.
    assert P.que_corrida_de_campanas_mirar(dt.datetime(2026, 12, 21, 6, 40, tzinfo=uy)) == (dt.date(2026, 12, 18), False)
    # Martes 9:00: la de hoy.
    assert P.que_corrida_de_campanas_mirar(dt.datetime(2026, 12, 22, 9, 0, tzinfo=uy)) == (dt.date(2026, 12, 22), True)


def test_el_estado_de_las_campanas_como_lo_contesta_el_servidor():
    """services/campanas_competencia.py contesta «terminada» (con la hora en «fin»), «fallo», «corriendo»,
    «esperando» o «sin corrida». Antes la prueba esperaba «termino» y daba «no anda» todos los días."""
    assert P.veredicto_campanas({"estado": "terminada", "fin": "2026-12-21T07:52:10-03:00"}, False) == ("anda", None)
    assert P.veredicto_campanas({"estado": "fallo", "error": "cortada"}, False)[0] == "no_anda"
    assert P.veredicto_campanas({"estado": "sin corrida"}, False)[0] == "no_anda"
    assert P.veredicto_campanas({"estado": "esperando"}, True)[0] == "no_se_pudo"
    assert P.veredicto_campanas({"estado": "esperando"}, False)[0] == "no_anda"


def test_la_retencion_de_cenefas_mira_la_corrida_de_ayer_de_verdad():
    ahora = dt.datetime(2026, 12, 23, 9, 50, tzinfo=dt.timezone.utc)
    jid = "0b0f7c2e-1d2a-4c55-9a6e-3c2b1a0f9e88"
    ayer = (ahora - dt.timedelta(hours=26)).isoformat()
    assert P.veredicto_retencion(f"corrida {jid}", ayer, ahora) == (jid, None)
    # Sin corrida anotada, o de hace menos de 25 horas: no se puede probar (nunca «anda» sin mirar).
    assert P.veredicto_retencion(None, ayer, ahora)[0] is None
    assert P.veredicto_retencion(f"corrida {jid}", (ahora - dt.timedelta(hours=3)).isoformat(), ahora)[0] is None


def test_lucia_con_las_columnas_y_la_mecanica_tiene_que_proponer_de_verdad():
    col = "PVP OFERTA ESC 12230640"
    assert P.veredicto_columnas_ia({"sugerencias": [{"header_display": col, "campo": "precio"}], "errores": []}, col) == (None, [])
    # La IA cayó: el servidor contesta 200 con «errores».
    assert P.veredicto_columnas_ia({"sugerencias": [], "errores": ["APIError: overloaded"]}, col)[0]
    assert P.veredicto_columnas_ia({"sugerencias": [], "ya_aprendidas": [{"header_display": col}], "errores": []}, col)[0]
    assert P.veredicto_columnas_ia({"sugerencias": [{"header_display": col, "campo": None}], "errores": []}, col)[0]
    det = "LLEVA 4 PAGA 3 ESC 12230640"
    # La respuesta siempre trae «familias»: eso solo no alcanza.
    assert P.veredicto_mecanica_ia({"sugerencias": [], "errores": [], "familias": {"mxn": "…"}}, det)[0]
    assert P.veredicto_mecanica_ia({"sugerencias": [{"ofertadet_display": det, "familia": "mxn"}], "errores": []}, det) == (None, [])
    assert P.veredicto_mecanica_ia({"sugerencias": [], "errores": ["timeout"], "familias": {}}, det)[0]


def test_solo_este_y_comparar_con_tienda():
    assert P.veredicto_solo_este({"coincidencias": [{"tienda": "ElDorado"}], "no_respondieron": []}, ["Ta-Ta", "ElDorado"]) == (None, [])
    assert P.veredicto_solo_este({"coincidencias": [], "no_respondieron": ["Ta-Ta", "ElDorado"]}, ["Ta-Ta", "ElDorado"])[0]
    assert P.veredicto_solo_este({"sin_encontrar": []}, ["Ta-Ta"])[0]
    leche = "Leche Entera Conaprole 1 L"
    assert P.veredicto_equivalente({"producto": {"nombre": "Leche entera Conaprole 1 l", "precio": 52}}, leche) == (None, [])
    assert P.veredicto_equivalente({"producto": {"nombre": "Yerba Canarias 1 kg", "precio": 300}}, leche)[0]


def test_comparar_con_tienda_sin_producto_es_aviso_y_la_ia_que_falla_es_rojo():
    # Tienda puede no venderlo: con la IA andando, «no hay» es aviso, no rojo (28/12/2026).
    leche = "Leche Entera Conaprole 1 L"
    problema, avisos = P.veredicto_equivalente({"producto": None, "ia": "usada"}, leche)
    assert problema is None and avisos
    problema, _ = P.veredicto_equivalente({"producto": None, "ia": "fallo", "ia_motivo": "cortada"}, leche)
    assert problema and "cortada" in problema


AHORA = dt.datetime(2026, 12, 29, 11, 0, tzinfo=dt.timezone.utc)


def _sin_catalogo(categoria="agotado"):
    """El 503 del catálogo con el texto que arma el servidor (aviso_sin_catalogo, 30/12/2026)."""
    from app.services import productos_ti as ti

    return {"detail": ti.aviso_sin_catalogo(ti.ErrorDeCatalogo("no respondió", categoria))}


def _catalogo_ti(n_items=15, horas=2, total_catalogo=53_000):
    return {"total": 41, "pagina": 1, "por_pagina": 15,
            "items": [{"sku": str(i), "nombre": f"Dulce de leche {i}", "precio": 100} for i in range(n_items)],
            "actualizado": (AHORA - dt.timedelta(hours=horas)).isoformat(), "total_catalogo": total_catalogo}


def test_la_busqueda_de_productos_ti_separa_el_catalogo_de_la_ia():
    """29/12/2026: el catálogo de Tienda no bajaba y el rojo salía de rebote en «Comparar con Tienda», como si
    fallara la IA. Ahora la búsqueda de Productos de TI dice qué pasó con el catálogo."""
    estado, error, avisos, detalle = P.veredicto_productos_ti(200, _catalogo_ti(), 900, AHORA, False)
    assert (estado, error, avisos) == ("anda", None, []) and detalle == "41 de 53000 en el catálogo, bajado hace 2 h"
    estado, error, _, _ = P.veredicto_productos_ti(200, _catalogo_ti(n_items=0), 900, AHORA, False)
    assert estado == "no_anda" and "no trajo nada para «dulce de leche»" in error
    # La renovación falla y el servicio sigue contestando con el catálogo viejo: anda, con aviso.
    estado, error, avisos, _ = P.veredicto_productos_ti(200, _catalogo_ti(horas=20), 900, AHORA, False)
    assert estado == "anda" and error is None and "hace 20 h" in avisos[0]
    # Un catálogo casi vacío no anda en producción; en seco (la copia) alcanza con que tenga algo.
    assert P.veredicto_productos_ti(200, _catalogo_ti(total_catalogo=40), 900, AHORA, False)[0] == "no_anda"
    assert P.veredicto_productos_ti(200, _catalogo_ti(total_catalogo=40), 900, AHORA, True)[0] == "anda"


@pytest.mark.parametrize("categoria", ["agotado", "rechazo", "columnas", "vacio", None])
def test_un_503_del_catalogo_dice_primero_el_motivo(categoria):
    """El 503 dice por qué no bajó el catálogo (30/12/2026): eso va primero y entra entero en el renglón del informe
    (corta a 160). Durante la espera de 15 minutos (un 503 rápido) dice el mismo motivo y que no fue un intento."""
    from app.services import productos_ti as ti

    motivo = ti._MOTIVOS.get(categoria, ti._MOTIVO_DESCONOCIDO)
    for ms in (10_300, 80):
        estado, error, _, _ = P.veredicto_productos_ti(503, _sin_catalogo(categoria), ms, AHORA, False)
        assert estado == "no_anda"
        assert error.startswith(f"el catálogo de Tienda Inglesa no baja: {motivo} (503 en {ms} ms"), error
        assert len(error) <= 160, error
        assert ("espera 15 min" in error) == (ms < 2000)


def test_un_503_sin_el_motivo_del_catalogo_dice_lo_que_se_sabe_por_el_tiempo():
    # Un 503 que no es el del catálogo (el proxy de Render, un servidor viejo): lo que dice el tiempo y lo que dijo.
    otro = {"detail": "Service Unavailable"}
    estado, error, _, _ = P.veredicto_productos_ti(503, otro, 10_300, AHORA, False)
    assert estado == "no_anda" and "503 en 10300 ms" in error and "no respondió (conexión de 10 s)" in error
    assert "Dijo: «Service Unavailable»" in error
    estado, error, _, _ = P.veredicto_productos_ti(503, None, 80, AHORA, False)
    assert estado == "no_anda" and "503 en 80 ms" in error and "espera tras un fallo" in error
    estado, error, _, _ = P.veredicto_productos_ti(0, None, 25_000, AHORA, False, "no contestó en 25 s")
    assert estado == "no_anda" and "no contestó" in error
    assert P.veredicto_productos_ti(403, {"detail": "Sin permiso"}, 50, AHORA, False)[1].startswith("403 en 50 ms")


def test_la_caida_del_catalogo_de_punta_a_punta(tmp_path, monkeypatch):
    """La caída del 29/12/2026, de punta a punta: el feed de Tienda Inglesa no contesta, el servidor de verdad
    contesta la búsqueda con el 503 y su motivo, y la prueba de la mañana lo dice primero en el informe. «Comparar
    con Tienda» queda gris con el mismo motivo y no se pide (no es la IA, no se gasta). La segunda búsqueda, durante
    la espera de 15 minutos, dice lo mismo."""
    import asyncio
    from types import SimpleNamespace

    import httpx
    import requests

    from app.core.deps import get_current_user
    from app.main import app
    from app.services import productos_ti as ti

    def sin_respuesta(*a, **k):
        raise requests.ConnectTimeout(f"HTTPSConnectionPool: timed out {ti.FEED_URL}")

    monkeypatch.setattr(ti.requests, "get", sin_respuesta)
    usuario = SimpleNamespace(id=1, is_superuser=False, es_externo=False, permissions=["precios.productos_ti"])

    async def buscar_dos_veces():
        # Lo mismo que pide la prueba de la mañana.
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba/api/v1") as c:
            return [await c.post("/productos-ti/buscar", json={"q": P.TERMINO_TI, "pagina": 1}) for _ in range(2)]

    ti._olvidar()
    app.dependency_overrides[get_current_user] = lambda: usuario
    try:
        intento, espera = asyncio.run(buscar_dos_veces())
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        ti._olvidar()
    assert intento.status_code == espera.status_code == 503, intento.text

    # La primera es el intento (la conexión de 10 s del feed); la segunda, la espera (un 503 rápido).
    for respuesta, ms in ((intento, 10_300), (espera, 80)):
        pl = _Falsa([PL.Respuesta(503, respuesta.json(), ms=ms),
                     PL.Respuesta(200, {"coincidencias": [{"tienda": "ElDorado"}], "no_respondieron": []}, ms=4000)])
        pl.yo = {"is_superuser": True}
        ctx = P.Contexto(plataforma=pl, web="w", entorno="produccion", en_seco=False, salida=tmp_path, mapa=MAPA,
                         hoy=LUNES, compartido={"items_de_la_busqueda": [{"nombre": "Leche Conaprole Entera 1 L"}]})
        resultados = P.paso_solo_este(ctx)
        por = {r["clave"]: r for r in resultados}
        buscar = por["productos-ti.buscar"]
        assert buscar["estado"] == "no_anda"
        assert buscar["error"].startswith("el catálogo de Tienda Inglesa no baja: el e-commerce tardó demasiado en "
                                          f"responder (503 en {ms} ms"), buscar["error"]
        assert ("espera 15 min" in buscar["error"]) == (ms < 2000)
        assert not any(x in buscar["error"].lower() for x in ("http", "imasdev", "timed out"))
        assert por["precios.solo-este"]["estado"] == "anda"
        comparar = por["precios.comparar-con-tienda"]
        assert comparar["estado"] == "no_se_pudo"
        assert comparar["error"].startswith("dependía de productos-ti.buscar: el catálogo de Tienda Inglesa no baja")
        assert ("POST", "/productos-ti/buscar") in pl.pedidos
        assert not any(url == "/precios/equivalente-ti" for _, url in pl.pedidos)
        informe = H.informe_md({"entorno": "produccion", "empezo_at": "2026-12-31T09:40:00+00:00",
                                "resultados": resultados})
        assert ("- `productos-ti.buscar`: el catálogo de Tienda Inglesa no baja: el e-commerce tardó demasiado en "
                f"responder (503 en {ms} ms") in informe
    # Con Comparar en gris, el rojo es de la búsqueda: tiene que ser crítica para que vaya a la pizarra como arreglo
    # del día y con mail a Ivan (salud.py falla), como iba cuando el rojo salía en Comparar.
    assert next(f for f in MAPA["funciones"] if f["clave"] == "productos-ti.buscar")["critica"] == "alta"


def test_sin_productos_de_la_busqueda_el_catalogo_igual_se_prueba(tmp_path):
    pl = _Falsa([PL.Respuesta(200, _catalogo_ti(), ms=900)])
    pl.yo = {"is_superuser": True}
    ctx = P.Contexto(plataforma=pl, web="w", entorno="produccion", en_seco=False, salida=tmp_path, mapa=MAPA,
                     hoy=LUNES)
    por = {r["clave"]: r["estado"] for r in P.paso_solo_este(ctx)}
    assert por == {"productos-ti.buscar": "anda", "precios.solo-este": "no_se_pudo",
                   "precios.comparar-con-tienda": "no_se_pudo"}


def test_la_leche_de_la_prueba_no_es_marca_propia_de_otra_cadena():
    items = [{"nombre": "Leche Ultra Entera TaTa 1 L"}, {"nombre": "Leche Ultra El Dorado 1 L"},
             {"nombre": "Leche Conaprole Ultra Entera 1 L"}]
    assert P.elegir_leche(items)["nombre"] == "Leche Conaprole Ultra Entera 1 L"
    assert P.es_marca_propia("Leche Géant entera 1 L") and P.es_marca_propia("Leche Ta-Ta 1 L")
    assert not P.es_marca_propia("Leche Conaprole Entera 1 L")
    assert not P.es_marca_propia("Leche descremada Discovery")   # «disco» solo como palabra
    # Si solo hay marcas propias, igual se prueba con una leche.
    assert P.elegir_leche(items[:1])["nombre"] == "Leche Ultra Entera TaTa 1 L"


def test_una_respuesta_de_la_ia_que_no_pudo_no_anda():
    don_tino = "No pude terminar de resolver tu consulta — probá reformularla o preguntá algo más puntual."
    assert P.respuesta_mala(don_tino, ("calendario", "tarea"))
    assert P.respuesta_mala("", ("lista",)) == "contestó vacío"
    assert P.respuesta_mala("Hola", ("lista",))
    assert P.respuesta_mala("Para cargarla, entrá al calendario, abrí la acción y tocá «Crear tarea».",
                            ("calendario", "tarea")) is None
    assert P.respuesta_mala("Las campañas de hoy son de bebidas y de lácteos, nada más que eso por ahora.", ("lista",))
    assert P.veredicto_perfil({"secciones": ["Bebidas"], "con_ia": False})  # la IA falló: no alcanza el texto
    assert P.veredicto_perfil({"secciones": ["Bebidas > Gaseosas"], "con_ia": True}) is None


def _visto(**kw):
    v = {"status": 200, "ms": 900, "final": "/precios", "quieta": True, "consola": [], "excepciones": [], "red": [],
         "texto": "Buscar precios en todas las cadenas, con el modal de marcas y el Excel."}
    v.update(kw)
    return v


def test_un_4xx_de_la_api_en_una_pantalla_con_permiso_no_anda():
    estado, problema, _ = P.veredicto_de_pantalla("/precios", ["precios.search"], True, "",
                                                  _visto(red=[(422, "GET", "/precios/cotizacion-dolar")]))
    assert estado == "no_anda" and "422" in problema
    estado, _, _ = P.veredicto_de_pantalla("/precios", ["precios.search"], True, "",
                                           _visto(red=[(404, "GET", "/watchlist/12")]))
    assert estado == "no_anda"
    # Un 403 de una parte de la pantalla que pide otro permiso, o la foto que ya no está: aviso, no falla.
    estado, _, avisos = P.veredicto_de_pantalla("/precios", ["precios.search"], True, "",
                                                _visto(red=[(403, "GET", "/precios/x"),
                                                            (404, "GET", "/calendario/entregas/3/imagenes/9")]))
    assert estado == "anda" and avisos and "403" in avisos[0]


def test_una_pantalla_de_superusuario_que_deja_entrar_es_un_agujero():
    ruta = "/materiales/cenefas/v2/jobs"
    texto = "Las últimas 20 corridas de cenefas de todos, con su estado, sus filas y sus errores para revisar."
    estado, problema, _ = P.veredicto_de_pantalla(ruta, ["superusuario"], False, "es solo de superusuarios",
                                                  _visto(final=ruta, texto=texto))
    assert estado == "no_anda" and "sin permiso" in problema
    # Lo esperado: la manda a /materiales/cenefas.
    estado, _, _ = P.veredicto_de_pantalla(ruta, ["superusuario"], False, "es solo de superusuarios",
                                           _visto(final="/materiales/cenefas", texto=texto))
    assert estado == "no_se_pudo"


def test_una_pantalla_que_falla_una_vez_y_anda_lleva_el_aviso(monkeypatch, tmp_path):
    class _Cosa:
        def new_page(self):
            return self

        def close(self):
            pass

    class _Nav:
        estado_sesion = {"cookies": []}

        def contexto(self, **kw):
            return _Cosa()

        def captura(self, *a):
            return None

    vistas = iter([_visto(final="/ayuda", red=[(500, "GET", "/guia")]), _visto(final="/ayuda")])
    monkeypatch.setattr(P, "_abrir", lambda nav, page, ruta, ms: next(vistas))
    mapa = {"funciones": [{"clave": "general.guia", "ruta": "/ayuda", "acceso": ["*"], "umbral_ms": 8000,
                           "humo": ["pantallas"]}]}
    ctx = P.Contexto(plataforma=PL.Plataforma("http://x/api/v1", "a", "b"), web="http://web", entorno="copia",
                     en_seco=True, salida=tmp_path, mapa=mapa, hoy=LUNES)
    ctx.navegador = _Nav()
    [r] = P.paso_pantallas(ctx)
    assert r["estado"] == "anda" and "falló una vez y se reintentó" in r["avisos"]


def test_las_cadenas_que_pidio_la_pantalla():
    assert P.cadenas_del_pedido("https://api/precios/buscar-vivo-stream?q=leche&cadenas=ElDorado%2CTa-Ta") == [
        "ElDorado", "Ta-Ta"]
    assert P.cadenas_del_pedido("https://api/precios/buscar-vivo-stream?q=leche") == []


# --------------------------------------------------------------------------- los resultados

def test_dos_pasos_sobre_lo_mismo_gana_el_peor_que_se_probo():
    r = H.combinar([
        P.res("precios.cotizacion", "anda", avisos=["lento"]),
        P.res("precios.cotizacion", "no_anda", error="la cotización es vieja"),
        P.res("rrss.borrar", "no_se_pudo", error="dependía"),
        P.res("rrss.borrar", "anda"),
    ])
    por = {x["clave"]: x for x in r}
    assert por["precios.cotizacion"]["estado"] == "no_anda" and por["precios.cotizacion"]["avisos"] == ["lento"]
    assert por["rrss.borrar"]["estado"] == "anda"  # se probó en un paso: no se pudo en el otro no la vuelve gris


def test_las_fases_se_juntan_y_lo_que_se_corto_no_anda():
    antes = [P.res("entrada.entrar", "anda"), P.res("rrss.pantalla", "anda")]
    ahora = [P.res("rrss.validar-planilla", "no_anda", error="x")]
    juntos = {r["clave"]: r["estado"] for r in H.juntar(antes, ahora)}
    assert juntos == {"entrada.entrar": "anda", "rrss.pantalla": "anda", "rrss.validar-planilla": "no_anda"}
    en_curso = {"paso": "rrss-mailing", "titulo": "Validación de RRSS con un mailing", "claves": [
        "rrss.validar-mailing", "rrss.abrir-una", "rrss.borrar"]}
    cortadas = H.lo_que_se_corto(en_curso, {"rrss.borrar"}, "a los 9 minutos")
    assert [(r["clave"], r["estado"]) for r in cortadas] == [("rrss.validar-mailing", "no_anda"),
                                                            ("rrss.abrir-una", "no_anda")]
    assert "se cortó" in cortadas[0]["error"] and H.lo_que_se_corto(None, set(), "") == []


def test_tandas_de_hasta_10_capturas():
    rs = [{"clave": f"a.{i}", "evidencia": "x"} for i in range(23)] + [{"clave": "b.1"}]
    tandas = H.en_tandas(rs)
    assert [sum("evidencia" in r for r in t) for t in tandas] == [10, 10, 3]
    assert sum(len(t) for t in tandas) == 24
    assert H.en_tandas([]) == [[]]


def test_el_informe_corto_no_pasa_de_30_lineas_y_dice_los_restos():
    datos = {"entorno": "produccion", "empezo_at": "2026-12-22T09:40:00+00:00", "commit": "a791b4b", "corte": None,
             "resultados": [P.res(f"x.{i}", "no_anda", error=f"falla {i}") for i in range(40)],
             "por_limpiar": [{"tipo": "rrss", "id": 81, "nombre": "ESCUADRÓN-PRUEBA-1.csv"}], "terminada": True}
    md = H.informe_md(datos)
    assert len(md.splitlines()) <= 30 and "🔴 40 no andan" in md and "rrss 81" in md


def test_la_corrida_se_guarda_despues_de_cada_paso_con_lo_que_falta_limpiar(tmp_path):
    archivo = tmp_path / "informe.json"
    corrida = H.Corrida(archivo, {"corrida": "humo-x", "entorno": "produccion", "empezo_at": "2026-12-22T09:40:00Z",
                                  "limpieza": [], "terminada": False}, [P.res("entrada.entrar", "anda")])
    ctx = P.Contexto(plataforma=PL.Plataforma("http://x/api/v1", "a", "b"), web="w", entorno="produccion",
                     en_seco=False, salida=tmp_path, mapa=MAPA, hoy=LUNES)
    corrida.ctx = ctx
    ctx.al_cambiar = corrida.guardar
    item = ctx.para_limpiar("rrss", "ESCUADRÓN-PRUEBA-12220640.csv")
    guardado = json.loads(archivo.read_text(encoding="utf-8"))
    assert guardado["por_limpiar"] == [{"tipo": "rrss", "nombre": "ESCUADRÓN-PRUEBA-12220640.csv", "id": None}]
    ctx.con_id(item, 81)
    ctx.limpiado(item)
    assert json.loads(archivo.read_text(encoding="utf-8"))["por_limpiar"] == []
    assert (tmp_path / "informe.md").exists()


def test_lo_que_tiene_que_salir_de_las_placas_de_ejemplo():
    def img(nombre, estado, sev):
        return {"nombre_archivo": nombre, "estado": estado,
                "filas": [{"campo": "oferta_precio", "estado": "x", "severidad": sev}]}

    bien = {"imagenes": [img("yerba.png", "ok", None), img("aceite.png", "diferencias", "error")]}
    assert P.revisar_rrss(bien, con_planilla=True)[0] == []
    mal = {"imagenes": [img("yerba.png", "diferencias", "error"), img("aceite.png", "ok", None)]}
    problemas = P.revisar_rrss(mal, con_planilla=True)[0]
    assert len(problemas) == 2 and "yerba" in problemas[0] and "aceite" in problemas[1]
    assert P.revisar_rrss({"imagenes": []}, con_planilla=False)[0] == ["no está la placa de la yerba"]


def test_las_placas_de_ejemplo_estan_en_el_repo():
    for carpeta in ("01-precio-simple", "02-tachado"):
        assert (P.PLACAS / carpeta / "placa.png").read_bytes()[:4] == b"\x89PNG"


def test_el_excel_chico_de_la_cenefa_llena_lo_que_reconoce():
    from openpyxl import Workbook, load_workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Cenefas"
    ws.append(["codigo", "descripcion", "precioAnterior", "precioOferta", "unidadMoneda", "ofertaDet"])
    for i in range(4):  # la plantilla del generador trae filas de ejemplo: no tienen que quedar
        ws.append([f"ej{i}", "Ejemplo", 1, 1, "$", "2x1"])
    plantilla = io.BytesIO()
    wb.save(plantilla)
    excel, esperado = P.excel_de_cenefa(plantilla.getvalue())
    filas = list(load_workbook(io.BytesIO(excel))["Cenefas"].iter_rows(values_only=True))
    assert filas[1][:5] == ("9990001", "Yerba Prueba Escuadrón 1 kg", 229, 189, "$") and filas[1][5] is None
    assert len(filas) == 3 and esperado == ["Yerba Prueba Escuadrón 1 kg", "189"]


def test_quien_llega_a_cada_pantalla():
    yo = {"permissions": ["rrss.view"], "assigned_locales": []}
    assert P._puede_llegar(["*"], yo) == (True, "")
    assert P._puede_llegar(["rrss.view", "rrss.validate"], yo) == (True, "")
    assert P._puede_llegar(["clientes_vip.view"], yo)[0] is False
    assert "superusuarios" in P._puede_llegar(["superusuario"], yo)[1]
    assert P._puede_llegar(["redexpres.manage", "local"], {**yo, "assigned_locales": ["EXPRES 1"]}) == (True, "")


def test_la_rotacion_de_la_noche_cubre_todo_en_la_semana():
    m = S.mapa()
    semana = [a["clave"] for d in range(5) for a in S.areas_de(d, m)]
    assert sorted(semana) == sorted(a["clave"] for a in m["areas"])
    assert S.areas_de(5, m) == []
    assert {a["clave"] for a in S.areas_de(1, m)} == {"rrss", "cenefas", "convertidor"}


def test_proximas_primero_lo_que_nunca_se_probo_y_las_criticas():
    panel = {"funciones": [
        {"clave": "a.vieja", "area": "a", "critica": "alta", "produccion": {"probado_at": "2026-12-01T00:00:00Z"}, "copia": None},
        {"clave": "a.nueva", "area": "a", "critica": "alta", "produccion": {"probado_at": "2026-12-21T00:00:00Z"}, "copia": None},
        {"clave": "a.nunca-baja", "area": "a", "critica": "baja", "produccion": None, "copia": None},
        {"clave": "a.nunca-alta", "area": "a", "critica": "alta", "produccion": None, "copia": None},
        {"clave": "b.otra", "area": "b", "critica": "alta", "produccion": None, "copia": None},
    ]}
    assert [f["clave"] for f in S.proximas(panel, "a", 3)] == ["a.nunca-alta", "a.nunca-baja", "a.vieja"]


def test_anotar_varias_de_una_vez_con_un_solo_login():
    ahora = dt.datetime(2026, 12, 22, 3, tzinfo=dt.timezone.utc)
    claves = {"tablero.mover", "tablero.buscar"}
    rs = S.resultados_a_anotar([{"clave": "tablero.mover", "estado": "no_anda", "error": "se duplica", "captura": "x.jpg"},
                                {"clave": "tablero.buscar", "estado": "anda", "ms": 900}], claves, ahora)
    assert [r["clave"] for r in rs] == ["tablero.mover", "tablero.buscar"] and rs[0]["captura"] == "x.jpg"
    for malo in ([{"clave": "tablero.inventada", "estado": "anda"}],
                 [{"clave": "tablero.mover", "estado": "anda"}, {"clave": "tablero.mover", "estado": "anda"}],
                 [{"clave": "tablero.mover", "estado": "tal vez"}]):
        with pytest.raises(SystemExit):
            S.resultados_a_anotar(malo, claves, ahora)
    # A mano nunca se anota como la prueba de la mañana.
    assert "humo" not in S.ORIGENES_A_MANO


def test_para_publicar_lleva_la_captura_solo_si_fallo(tmp_path):
    captura = tmp_path / "x.jpg"
    captura.write_bytes(b"\xff\xd8\xff" + b"0" * 100)
    falla = P.res("rrss.excel", "no_anda", error="x", captura=str(captura))
    anda = P.res("rrss.borrar", "anda", captura=str(captura))
    assert "evidencia" in H.para_publicar(falla, tmp_path)
    assert "evidencia" not in H.para_publicar(anda, tmp_path) and "captura" not in H.para_publicar(anda, tmp_path)
    json.dumps(H.para_publicar(falla, tmp_path))


def test_repetir_corre_los_pasos_que_cubren_esas_claves():
    assert H.pasos_de_las_claves(["rrss.excel", "rrss.borrar", "cenefas.bajar", "admin.roles", "inventada",
                                  "escuadron.salud"], MAPA) == ["rrss-planilla", "rrss-mailing", "cenefa-chica"]
