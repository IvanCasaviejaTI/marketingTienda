"""La prueba de la mañana (skill prueba-de-punta-a-punta, 22/12/2026): lo que se puede probar sin red ni navegador.

- El registro de pasos: los del día (la IA rota de lunes a jueves), las dependencias y lo que pide cada uno.
- Los resguardos de producción: la cuenta con permisos de más no corre; en el login, el primer 401 corta sin reintentar
  (al quinto error la cuenta se bloquea); una cuenta que pide cambiar la clave corta con el motivo.
- Nunca se imprime un pase, una clave ni un mail (tapar).
- Cómo se juntan los resultados de dos pasos sobre lo mismo, las tandas de capturas y el informe corto.
- Lo que tiene que salir de las placas de ejemplo de RRSS, el Excel chico de la cenefa y la rotación de la noche.
"""
import datetime as dt
import importlib.util
import io
import json
import pathlib
import sys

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


# --------------------------------------------------------------------------- el registro

def test_los_pasos_del_dia_y_la_ia_que_rota():
    martes = [p.id for p in R.pasos_del_dia(LUNES + dt.timedelta(days=1))]
    assert "rrss-planilla" in martes and "rrss-mailing" in martes and "ia-martes" in martes
    assert "ia-lunes" not in martes and "ia-jueves" not in martes
    jueves = [p.id for p in R.pasos_del_dia(LUNES + dt.timedelta(days=3))]
    assert "ia-jueves" in jueves
    assert [p.id for p in R.pasos_del_dia(LUNES, fase="preparar")] == ["servidor", "entrar"]
    assert R.pasos_del_dia(LUNES + dt.timedelta(days=5)) == []  # sábado: no hay prueba
    with pytest.raises(ValueError):
        R.pasos_del_dia(LUNES, solo=("inventado",))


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


def test_la_cuenta_con_permisos_de_mas_no_corre():
    assert R.permisos_peligrosos(R.PERMISOS_DE_LA_CUENTA) == []
    assert R.permisos_peligrosos(["rrss.view", "platform.admin", "clientes_vip.view", "escuadron.contar",
                                  "cenefas.edit", "facturacion.upload"]) == [
        "cenefas.edit", "clientes_vip.view", "escuadron.contar", "facturacion.upload", "platform.admin"]
    assert R.permisos_peligrosos([], superusuario=True) == ["superusuario"]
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


def test_tandas_de_hasta_10_capturas():
    rs = [{"clave": f"a.{i}", "evidencia": "x"} for i in range(23)] + [{"clave": "b.1"}]
    tandas = H.en_tandas(rs)
    assert [sum("evidencia" in r for r in t) for t in tandas] == [10, 10, 3]
    assert sum(len(t) for t in tandas) == 24
    assert H.en_tandas([]) == [[]]


def test_el_informe_corto_no_pasa_de_30_lineas_ni_trae_secretos():
    datos = {"entorno": "produccion", "empezo_at": "2026-12-22T09:40:00+00:00", "commit": "a791b4b", "corte": None,
             "resultados": [P.res(f"x.{i}", "no_anda", error=f"falla {i}") for i in range(40)]}
    md = H.informe_md(datos)
    assert len(md.splitlines()) <= 30 and "🔴 40 no andan" in md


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


def test_para_publicar_lleva_la_captura_solo_si_fallo(tmp_path):
    captura = tmp_path / "x.jpg"
    captura.write_bytes(b"\xff\xd8\xff" + b"0" * 100)
    falla = P.res("rrss.excel", "no_anda", error="x", captura=str(captura))
    anda = P.res("rrss.borrar", "anda", captura=str(captura))
    assert "evidencia" in H.para_publicar(falla, tmp_path)
    assert "evidencia" not in H.para_publicar(anda, tmp_path) and "captura" not in H.para_publicar(anda, tmp_path)
    json.dumps(H.para_publicar(falla, tmp_path))


def test_repetir_corre_los_pasos_que_cubren_esas_claves():
    import json as _json

    mapa = _json.loads((RAIZ / "backend" / "app" / "data" / "mapa_de_pruebas.json").read_text(encoding="utf-8"))
    assert H.pasos_de_las_claves(["rrss.excel", "rrss.borrar", "cenefas.bajar", "admin.roles", "inventada"], mapa) == [
        "rrss-planilla", "rrss-mailing", "cenefa-chica"]
