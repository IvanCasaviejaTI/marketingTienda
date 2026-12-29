"""Las campañas de la competencia desde el 07/12/2026: la corrida del servidor (lo que guarda, en el
Storage o sin historial), lo que Valentina lee en los banners (por huella, sin pisar las bases),
completar desde la nube lo que faltó, el chequeo antes de mandar el mail y el cliente de la
plataforma. Sin red: Storage en una carpeta, scrapeo y plataforma falsos."""
import datetime as dt
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest
from openpyxl import load_workbook
from PIL import Image

CAMPANAS = Path(__file__).resolve().parents[1] / "scripts" / "campanas"
sys.path.insert(0, str(CAMPANAS))
import almacen_campanas as alm  # noqa: E402
import campanas_del_dia as cd  # noqa: E402
import chequeo_antes_de_mandar as ch  # noqa: E402
import completar_desde_la_nube as cn  # noqa: E402
import corrida_en_la_plataforma as cp  # noqa: E402
import lecturas_valentina as lv  # noqa: E402
import plataforma_campanas as pc  # noqa: E402

FECHA = "2026-12-07"
H1, H2, H3 = "1" * 40, "2" * 40, "3" * 40


def _fila(cadena, clave, **kw):
    f = {"cadena": cadena, "clave": clave, "promo": f"promo {clave}", "dias": "", "medio_condicion": "",
         "vigencia": "No indicada", "desde": None, "hasta": None, "posicion": "", "orden": 999, "fuente": "",
         "otras_fuentes": [], "imagen": "", "imagen_local": "", "imagen_hash": "", "tipo": "",
         "origen": "Banner de portada", "nota": "", "ocr": ""}
    f.update(kw)
    return f


def _dia(promos, cadenas=None, **kw):
    cadenas = cadenas or {c: {"filas": sum(f["cadena"] == c for f in promos), "nuevas": 0, "estado": "ok",
                              "detalle": "", "sitio": "", "camino": "plataforma"} for c in {f["cadena"] for f in promos}}
    return {"fecha": FECHA, "promos": promos, "cadenas": cadenas, "nuevas_hoy": [], "avisos": [], "info": ["Cómo"], **kw}


def _imagen(ruta: Path, ancho=2400, alto=600, modo="RGB") -> Path:
    Image.new(modo, (ancho, alto), "red" if modo == "RGB" else (255, 0, 0, 128)).save(ruta, "PNG")
    return ruta


# ── El Storage ────────────────────────────────────────────────────────────────

def test_las_claves_solo_salen_de_fechas_huellas_y_los_dos_archivos(tmp_path):
    assert alm.clave_dia(FECHA) == "campanas/2026-12-07.json"
    assert alm.clave_dia(FECHA, "resumen") == "campanas/resumen/2026-12-07.json"
    assert alm.clave_banner(H1) == f"campanas/banners/{H1}.jpg"
    for malo in ("../../etc/passwd", "2026-13-40", ""):
        with pytest.raises(ValueError):
            alm.clave_dia(malo)
    with pytest.raises(ValueError):
        alm.clave_banner("../x")
    with pytest.raises(ValueError):
        alm.clave_suelto("../../.env")
    local = alm.AlmacenLocal(tmp_path)
    with pytest.raises(ValueError):
        local.guardar("campanas/../../fuera.txt", b"x")
    local.guardar("campanas/aprendizajes.md", b"hola")
    assert local.leer("campanas/aprendizajes.md") == b"hola" and local.existe("campanas/aprendizajes.md")
    assert local.leer("campanas/procesados.txt") is None


def test_lo_viejo_se_borra_un_anio_los_dias_y_7_dias_los_banners():
    hoy = dt.date(2026, 12, 7)
    ayer = dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc)
    hace_8 = dt.datetime(2026, 11, 29, tzinfo=dt.timezone.utc)
    claves = [("campanas/2025-12-01.json", ayer), ("campanas/2025-12-01.xlsx", ayer),
              ("campanas/resumen/2025-12-01.json", ayer), ("campanas/estado/2025-12-01.json", ayer),
              ("campanas/2026-12-04.json", ayer), (f"campanas/banners/{H1}.jpg", hace_8),
              (f"campanas/banners/{H2}.jpg", ayer), ("campanas/aprendizajes.md", hace_8),
              ("campanas/lecturas.json", hace_8)]
    claves.append(("campanas/secciones/2025-12-01.json", ayer))
    assert sorted(alm.a_borrar(claves, hoy)) == sorted([
        "campanas/2025-12-01.json", "campanas/2025-12-01.xlsx", "campanas/resumen/2025-12-01.json",
        "campanas/estado/2025-12-01.json", "campanas/secciones/2025-12-01.json", f"campanas/banners/{H1}.jpg"])
    # Un banner viejo que sigue en la portada se queda (Mi competencia lo muestra).
    assert f"campanas/banners/{H1}.jpg" not in alm.a_borrar(claves, hoy, {H1})
    assert alm.clave_dia("2026-12-07", "secciones") == "campanas/secciones/2026-12-07.json"
    lecturas = {H1: {"promo": "x", "vista": "2025-11-01"}, H2: {"promo": "y", "vista": "2026-12-01"}, "malo": {}}
    assert list(alm.podar_lecturas(lecturas, hoy)) == [H2]


class _S3Falso:
    def __init__(self):
        self.objetos, self.existe = {}, False

    def head_bucket(self, Bucket):
        if not self.existe:
            raise RuntimeError("NoSuchBucket")

    def create_bucket(self, Bucket):
        self.existe = True

    def get_object(self, Bucket, Key):
        if Key not in self.objetos:
            e = RuntimeError("no está")
            e.response = {"Error": {"Code": "NoSuchKey"}}
            raise e
        return {"Body": io.BytesIO(self.objetos[Key])}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objetos[Key] = Body

    def get_paginator(self, _):
        objetos = self.objetos

        class P:
            def paginate(self, Bucket, Prefix=""):
                return [{"Contents": [{"Key": k, "LastModified": dt.datetime(2026, 12, 7, tzinfo=dt.timezone.utc)}
                                      for k in sorted(objetos) if k.startswith(Prefix)]}]
        return P()

    def delete_object(self, Bucket, Key):
        self.objetos.pop(Key)


def test_el_storage_crea_su_bucket_y_lo_que_no_esta_es_none():
    s3 = _S3Falso()
    a = alm.AlmacenS3(s3, "campanas-competencia")
    assert a.hay_historial and a.leer("campanas/2026-12-07.json") is None and a.listar() == []
    a.guardar_json(alm.LECTURAS, {H1: {"promo": "x"}})
    assert s3.existe and a.leer_json(alm.LECTURAS) == {H1: {"promo": "x"}}
    assert alm.dias_guardados(a) == []


def test_sin_la_clave_del_storage_va_a_una_carpeta_sin_historial(monkeypatch, tmp_path):
    for v in alm.hc.VARIABLES:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("CAMPANAS_CARPETA_LOCAL", str(tmp_path))
    a = alm.abrir()
    assert isinstance(a, alm.AlmacenLocal) and not a.hay_historial and a.carpeta == tmp_path


# ── La corrida del servidor ───────────────────────────────────────────────────

def _scrapeo_falso(tmp_path, llamadas):
    """Lo que dejaría campanas_del_dia.main: dos banners (uno ya leído) y unas bases."""
    img1, img2 = _imagen(tmp_path / "a.png"), _imagen(tmp_path / "b.png", 800, 200)

    def scrapeo(argv):
        llamadas.append(argv)
        salida = Path(argv[argv.index("--salida") + 1])
        promos = [_fila("Disco", "b1", imagen_local=str(img1), imagen_hash=H1, posicion="Carrusel principal 1/3", orden=1),
                  _fila("Disco", "b2", imagen_local=str(img2), imagen_hash=H2, orden=2),
                  _fila("Ta-Ta", "t1", origen="Bases y condiciones", tipo=cd.TIPO_CADENA)]
        datos = _dia(promos, ocr="OCR desactivado (--sin-ocr)")
        (salida / f"campanas_{FECHA}.json").write_text(json.dumps(datos), encoding="utf-8")
        return 0
    return scrapeo


def test_la_corrida_guarda_el_dia_el_excel_el_resumen_y_los_banners(tmp_path):
    almacen = alm.AlmacenLocal(tmp_path / "storage", hay_historial=True)
    almacen.guardar_json(alm.clave_dia("2026-12-04"), _dia([_fila("Disco", "b1")], fecha="2026-12-04"))
    almacen.guardar_json(alm.clave_dia("2025-11-01"), _dia([], fecha="2025-11-01"))  # de hace más de un año
    almacen.guardar_json(alm.LECTURAS, {H2: {"promo": "Coca-Cola", "vista": "2026-12-04"}})
    llamadas = []
    estado = cp.correr(FECHA, tmp_path / "trabajo", almacen, _scrapeo_falso(tmp_path, llamadas))

    argv = llamadas[0]
    assert "--sin-ocr" in argv and argv[argv.index("--camino") + 1] == "plataforma"
    assert Path(argv[argv.index("--anterior") + 1]).name == "2026-12-04.json"  # compara con el último día
    assert estado["estado"] == "terminada" and estado["filas"] == 3 and estado["banners_nuevos"] == 2
    assert estado["historial"] == "ok" and almacen.leer_json(alm.clave_dia(FECHA, "estado"))["estado"] == "terminada"
    # Los dos banners, también el que ya leyó (Mi competencia los muestra), achicados a 1280 px y en JPEG.
    assert almacen.existe(alm.clave_banner(H1)) and almacen.existe(alm.clave_banner(H2))
    img = Image.open(io.BytesIO(almacen.leer(alm.clave_banner(H1))))
    assert img.format == "JPEG" and img.width == 1280
    dia = almacen.leer_json(alm.clave_dia(FECHA))
    assert all(f["imagen_local"] == "" for f in dia["promos"]) and dia["historial"] == "ok"
    assert almacen.leer(alm.clave_dia(FECHA, "excel"))[:2] == b"PK"
    assert almacen.leer_json(alm.clave_dia(FECHA, "resumen"))["fecha"] == FECHA
    assert almacen.leer_json(alm.LECTURAS)[H2]["vista"] == FECHA  # el leído se vio hoy
    assert alm.dias_guardados(almacen) == ["2026-12-04", FECHA]  # el de hace más de un año se fue


def test_sin_historial_corre_igual_y_lo_dice(tmp_path):
    almacen = alm.AlmacenLocal(tmp_path / "storage")
    llamadas = []
    estado = cp.correr(FECHA, tmp_path / "trabajo", almacen, _scrapeo_falso(tmp_path, llamadas), intento=2)
    assert "--anterior" not in llamadas[0]
    assert estado["estado"] == "terminada" and estado["historial"] == "sin historial" and estado["intento"] == 2
    dia = almacen.leer_json(alm.clave_dia(FECHA))
    assert any(x.startswith("Sin historial") for x in dia["avisos"])


def test_si_la_corrida_falla_queda_el_estado_sin_el_texto_del_error(monkeypatch, tmp_path, capsys):
    almacen = alm.AlmacenLocal(tmp_path)
    monkeypatch.setattr(alm, "abrir", lambda: almacen)

    def falla(*_a, **_k):
        raise RuntimeError("https://secreto.storage.test/clave")
    monkeypatch.setattr(cp, "correr", falla)
    assert cp.main(["--fecha", FECHA, "--intento", "2"]) == 1
    estado = almacen.leer_json(alm.clave_dia(FECHA, "estado"))
    assert estado["estado"] == "fallo" and estado["error"].startswith("RuntimeError") and estado["intento"] == 2
    assert "secreto" not in json.dumps(estado) and "secreto" not in capsys.readouterr().out


def test_achicar_deja_un_jpeg_de_1280_y_aguanta_transparencias(tmp_path):
    grande = Image.open(io.BytesIO(cp.achicar(_imagen(tmp_path / "g.png").read_bytes())))
    assert (grande.format, grande.width, grande.height) == ("JPEG", 1280, 320)
    chica = Image.open(io.BytesIO(cp.achicar(_imagen(tmp_path / "c.png", 600, 100, "RGBA").read_bytes())))
    assert (chica.format, chica.width) == ("JPEG", 600)


# ── Solo algunas cadenas (para completar desde la nube) ───────────────────────

def test_solo_cadenas_corre_lo_pedido_y_anota_el_camino(monkeypatch, tmp_path):
    llamadas = []

    def recolector(nombre, items):
        def fn(*_a, **_k):
            llamadas.append(nombre)
            return items
        return fn
    monkeypatch.setattr(cd, "recolectar_gdu", recolector("gdu", [cd.item("Disco", "bases", "Lunes Santander")]))
    monkeypatch.setattr(cd, "recolectar_santander", recolector("santander", [
        cd.item("Disco", "bases", "Santander en Disco"), cd.item("Ta-Ta", "bases", "Santander en Ta-Ta")]))
    monkeypatch.setattr(cd, "recolectar_tata", recolector("tata", [cd.item("Ta-Ta", "bases", "Martes BROU 20%")]))
    monkeypatch.setattr(cd, "recolectar_eldorado", recolector("eldorado", []))
    monkeypatch.setattr(cd, "recolectar_bancos", recolector("bancos", []))
    monkeypatch.setattr(cd, "modulos_de_cadenas", lambda: [])
    cd.main(["--salida", str(tmp_path), "--fecha", FECHA, "--sin-ocr", "--solo-cadenas", "Ta-Ta",
             "--camino", "Valentina directo"])
    datos = json.loads((tmp_path / f"campanas_{FECHA}.json").read_text(encoding="utf-8"))
    assert "gdu" not in llamadas and "eldorado" not in llamadas and {"tata", "santander", "bancos"} <= set(llamadas)
    assert {f["cadena"] for f in datos["promos"]} == {"Ta-Ta"} and list(datos["cadenas"]) == ["Ta-Ta"]
    assert datos["cadenas"]["Ta-Ta"]["camino"] == "Valentina directo" and datos["info"]
    hoja = load_workbook(tmp_path / f"campanas_{FECHA}.xlsx")["Cómo se armó"]
    assert any("Ta-Ta: Valentina directo" in str(c.value) for c in hoja["A"])


# ── Lo que lee Valentina ──────────────────────────────────────────────────────

def test_las_lecturas_se_validan():
    assert lv.validar({H1: {"promo": " Coca-Cola  2x1 ", "tipo": "marca", "anunciante": "Coca-Cola"}}) == {
        H1: {"promo": "Coca-Cola 2x1", "tipo": "marca", "anunciante": "Coca-Cola"}}
    for malo, que in [({"abc": {"promo": "x"}}, "huella"), ({H1: {"promo": ""}}, "falta promo"),
                      ({H1: {"promo": "x", "tipo": "otra"}}, "tipo"), ({H1: {"promo": "x", "desde": "7/12"}}, "AAAA-MM-DD"),
                      ({H1: {"promo": "x", "url": "http://x"}}, "campos que no van"), ([], "objeto")]:
        with pytest.raises(ValueError, match=que):
            lv.validar(malo)


def test_pendientes_primero_el_carrusel_sin_repetir_sin_lo_leido_y_con_tope(tmp_path):
    (tmp_path / f"{H1}.jpg").write_bytes(b"x")
    (tmp_path / f"{H2}.jpg").write_bytes(b"x")
    datos = _dia([_fila("Disco", "a", imagen_hash=H2, orden=101), _fila("Disco", "b", imagen_hash=H1, orden=2),
                  _fila("Devoto", "c", imagen_hash=H1, orden=1), _fila("Ta-Ta", "d", imagen_hash=H3, orden=1),
                  _fila("Ta-Ta", "e", imagen_hash="4" * 40, orden=3)])
    r = lv.pendientes(datos, {H3: {"promo": "leído"}}, tmp_path, tope=1)
    assert [x["huella"] for x in r["para_leer"]] == [H1] and r["para_leer"][0]["filas"] == ["b", "c"]
    assert r["quedan_por_el_tope"] == 1 and r["ya_leidos"] == 1
    assert [x["huella"] for x in r["sin_imagen"]] == ["4" * 40]


def test_la_lectura_completa_el_banner_y_no_pisa_las_bases(tmp_path):
    banner = _fila("Géant", "b", imagen_hash=H1, promo="[Banner] Destacado", posicion="Carrusel principal 1/9", orden=1)
    bases = _fila("Disco", "s", imagen_hash=H2, origen="Bases y condiciones + banner", tipo=cd.TIPO_BANCO,
                  promo="Lunes 15% Santander", dias="Lunes", medio_condicion="Santander",
                  desde="2026-12-01", hasta="2026-12-31", vigencia="01/12/2026 – 31/12/2026")
    datos = _dia([banner, bases])
    lecturas = lv.sumar({}, lv.validar({
        H1: {"promo": "Coca-Cola 2,25 L", "anunciante": "Coca-Cola", "tipo": "marca", "porcentaje": "20%",
             "dias": "Todos los días", "desde": "2026-12-07", "hasta": "2026-12-14"},
        H2: {"promo": "Hasta 30% con Santander", "tipo": "cadena", "dias": "Martes", "medio_condicion": "OCA",
             "desde": "2026-12-08"}}), FECHA)
    assert lv.aplicar(datos, lecturas) == 2
    b, s = datos["promos"]
    assert b["promo"] == "[Banner] Coca-Cola 2,25 L (20%)" and b["tipo"] == "Pauta de una marca: Coca-Cola"
    assert b["dias"] == "Todos los días" and b["vigencia"].startswith("07/12/2026 – 14/12/2026")
    assert b["origen"] == "Banner de portada + imagen, leída por Valentina" and b["leida_por_valentina"]
    # Las bases mandan: lo de la imagen va a las notas y solo completa lo vacío.
    assert (s["promo"], s["dias"], s["medio_condicion"], s["tipo"]) == ("Lunes 15% Santander", "Lunes", "Santander", cd.TIPO_BANCO)
    assert s["desde"] == "2026-12-01" and s["nota"] == "La imagen dice: Hasta 30% con Santander"
    assert lv.aplicar(datos, lecturas) == 2 and s["nota"] == "La imagen dice: Hasta 30% con Santander"  # dos veces, igual
    assert lecturas[H1]["leida"] == FECHA


def test_aplicar_desde_la_linea_de_comandos_rehace_el_excel_con_el_tipo(tmp_path):
    dia = tmp_path / f"campanas_{FECHA}.json"
    dia.write_text(json.dumps(_dia([_fila("Géant", "b", imagen_hash=H1, promo="[Banner] Destacado")])), encoding="utf-8")
    (tmp_path / "mis.json").write_text(json.dumps({H1: {"promo": "Samsung TV", "tipo": "marca", "anunciante": "Samsung"}}),
                                       encoding="utf-8")
    assert lv.main(["aplicar", "--dia", str(dia), "--lecturas", str(tmp_path / "lecturas.json"),
                    "--nuevas", str(tmp_path / "mis.json")]) == 0
    assert H1 in json.loads((tmp_path / "lecturas.json").read_text(encoding="utf-8"))
    wb = load_workbook(dia.with_suffix(".xlsx"))
    fila = [c.value for c in wb["Promos de hoy"][2]]
    assert fila[1] == "[Banner] Samsung TV" and fila[2] == "Pauta de una marca: Samsung"
    assert any("Géant: plataforma + imagen leída por Valentina" in str(c.value) for c in wb["Cómo se armó"]["A"])
    (tmp_path / "mala.json").write_text(json.dumps({"x": {"promo": "y"}}), encoding="utf-8")
    assert lv.main(["aplicar", "--dia", str(dia), "--lecturas", str(tmp_path / "lecturas.json"),
                    "--nuevas", str(tmp_path / "mala.json")]) == 2


# ── Completar desde la nube ───────────────────────────────────────────────────

def test_son_22_cadenas():
    esperadas = cn.cadenas_esperadas()
    assert len(esperadas) == 22 and esperadas[:5] == cd.ORDEN_CADENAS and "FarmaShop" in esperadas


def test_faltan_las_que_no_estan_no_se_leyeron_o_salieron_vacias_menos_las_bloqueadas():
    esperadas = ["Disco", "Fama", "LOi", "FarmaShop", "Pigalle"]
    datos = _dia([_fila("Disco", "a")], cadenas={
        "Disco": {"estado": "ok", "filas": 1}, "Fama": {"estado": cd.NO_SE_PUDO, "detalle": "HTTP 500", "filas": 0},
        "LOi": {"estado": "ok", "filas": 0}, "FarmaShop": {"estado": cd.NO_SE_PUDO, "detalle": "HTTP 403", "filas": 0}})
    r = cn.faltan(datos, esperadas)
    assert r["correr"] == ["Fama", "LOi", "Pigalle"] and list(r["bloqueadas"]) == ["FarmaShop"]
    assert "HTTP 500" in r["motivos"]["Fama"] and r["motivos"]["LOi"] == "en la plataforma salió vacía"
    todo = cn.faltan(None, esperadas)
    assert todo["todas"] and todo["correr"] == ["Disco", "Fama", "LOi", "Pigalle"]


def test_unir_toma_de_la_nube_lo_que_salio_mejor_y_deja_lo_demas():
    plataforma = _dia([_fila("Disco", "d1"), _fila("Fama", "viejo")], cadenas={
        "Disco": {"estado": "ok", "filas": 1, "camino": "plataforma"},
        "Fama": {"estado": "ok", "filas": 0, "camino": "plataforma"},
        "LOi": {"estado": cd.NO_SE_PUDO, "detalle": "HTTP 500", "filas": 0, "camino": "plataforma"}})
    plataforma["nuevas_hoy"] = ["d1", "viejo"]
    directo = _dia([_fila("Fama", "f1"), _fila("Fama", "f2")], cadenas={
        "Fama": {"estado": "ok", "filas": 2, "camino": "Valentina directo"},
        "LOi": {"estado": cd.NO_SE_PUDO, "detalle": "ConnectionError", "filas": 0}})
    directo["nuevas_hoy"] = ["f2"]
    directo["avisos"] = ["HTTP 500 loi"]
    r = cn.unir(plataforma, directo, ["Fama", "LOi"])
    assert [f["clave"] for f in r["promos"]] == ["d1", "f1", "f2"]
    assert r["nuevas_hoy"] == ["d1", "f2"]
    assert r["cadenas"]["Fama"]["camino"] == cn.CAMINO_NUBE and r["cadenas"]["Disco"]["camino"] == "plataforma"
    assert r["cadenas"]["LOi"]["estado"] == cd.NO_SE_PUDO
    assert r["cadenas"]["LOi"]["detalle"] == "HTTP 500; desde la nube: ConnectionError"
    assert "(nube) HTTP 500 loi" in r["avisos"] and any("Completadas desde la nube" in x for x in r["info"])
    sola = cn.unir(None, directo, ["Fama", "LOi"])
    assert sola["promos"] == directo["promos"] and "no estuvo" in sola["info"][0]


# ── El chequeo antes de mandar ────────────────────────────────────────────────

def test_con_todo_y_el_historial_esta_listo():
    esperadas = ["Disco", "LOi"]
    datos = _dia([_fila("Disco", "a", imagen_hash=H1, posicion="Carrusel principal 1/9")], cadenas={
        "Disco": {"estado": "ok", "filas": 1, "camino": "plataforma"}, "LOi": {"estado": "ok", "filas": 0}})
    r = ch.chequear(datos, "ok", {H1: {"promo": "x"}}, esperadas)
    assert r["listo"] and r["faltan"] == [] and r["alerta_a_ivan"] is None and r["para_el_mail"] == []
    assert r["cadenas"][1]["nota"] == "se leyó y no tiene campañas publicadas hoy"
    assert r["banners"] == {"con_imagen": 1, "sin_leer": 0}


def test_si_falta_una_cadena_o_el_historial_va_el_aviso_a_ivan_y_la_linea_del_mail():
    esperadas = ["Disco", "FarmaShop", "Fama"]
    datos = _dia([_fila("Disco", "a", imagen_hash=H1, posicion="Carrusel principal 1/9")], cadenas={
        "Disco": {"estado": "ok", "filas": 1},
        "FarmaShop": {"estado": cd.NO_SE_PUDO, "detalle": "HTTP 403", "filas": 0, "camino": "plataforma"}})
    r = ch.chequear(datos, "fallo: la lista de días no respondió", {}, esperadas)
    assert not r["listo"] and [x["cadena"] for x in r["faltan"]] == ["FarmaShop", "Fama"]
    assert r["faltan"][0]["motivo"].startswith("HTTP 403; su sitio bloquea")
    assert r["faltan"][1]["motivo"] == "no está en el resultado del día"
    assert r["para_el_mail"][0].startswith("FarmaShop: no se pudo leer hoy (HTTP 403")
    assert "sin comparar" in r["para_el_mail"][-1].lower()
    assert r["alerta_a_ivan"].startswith("Campañas de la competencia del 07/12") and "Fama" in r["alerta_a_ivan"]
    assert r["banners"]["sin_leer"] == 1


def test_una_cadena_de_gdu_sin_el_carrusel_principal_no_esta_lista():
    # 23/12/2026: GDU cambió cómo arma el carrusel; las tres salieron «ok» con solo banners de abajo.
    esperadas = ["Disco", "Devoto", "Géant", "LOi"]
    datos = _dia([_fila("Disco", "a", posicion="Banner de portada 1"),
                  _fila("Devoto", "b", posicion="Banner de portada 2; Carrusel principal 3/10",
                        imagen="https://x/1.webp"),
                  _fila("Géant", "c", posicion="Banner de portada 1"), _fila("LOi", "d")])
    r = ch.chequear(datos, "ok", {}, esperadas)
    assert not r["listo"] and r["faltan"] == [] and r["gdu_sin_carrusel"] == ["Disco", "Géant"]
    assert "carrusel principal de Disco, Géant" in r["alerta_a_ivan"]
    assert [x.split(":")[0] for x in r["para_el_mail"]] == ["Disco", "Géant"]
    assert "sin el carrusel principal" in r["para_el_mail"][0]


def test_una_cadena_de_gdu_que_falta_no_se_avisa_dos_veces():
    datos = _dia([_fila("Disco", "a", posicion="Carrusel principal 1/9", imagen="https://x/1.webp")],
                 cadenas={"Disco": {"estado": "ok", "filas": 1},
                          "Devoto": {"estado": cd.NO_SE_PUDO, "detalle": "HTTP 500", "filas": 0}})
    r = ch.chequear(datos, "ok", {}, ["Disco", "Devoto"])
    assert r["gdu_sin_carrusel"] == [] and [x["cadena"] for x in r["faltan"]] == ["Devoto"]
    assert len(r["para_el_mail"]) == 1


def test_el_carrusel_de_gdu_casi_sin_imagen_no_esta_listo():
    # Si GDU renombra el atributo de la carga diferida, las diapositivas salen con imagen="" y sin hash:
    # el carrusel «se leyó», pero sin los banners no hay campañas que leer.
    datos = _dia([_fila("Disco", "a", posicion="Carrusel principal 1/3"),
                  _fila("Disco", "b", posicion="Carrusel principal 2/3"),
                  _fila("Disco", "c", posicion="Carrusel principal 3/3", imagen="https://x/3.webp", imagen_hash=H1)])
    r = ch.chequear(datos, "ok", {H1: {"promo": "x"}}, ["Disco"])
    assert not r["listo"] and r["faltan"] == [] and r["gdu_sin_carrusel"] == []
    assert r["gdu_carrusel_sin_imagen"] == ["Disco"]
    assert len(r["para_el_mail"]) == 1 and "2 de 3" in r["para_el_mail"][0]
    assert r["para_el_mail"][0].startswith("Disco: se leyó el carrusel principal")
    assert r["alerta_a_ivan"] is not None and "casi sin imágenes" in r["alerta_a_ivan"]


def _carrusel(cadena, con, sin, **kw):
    """Filas del carrusel de una cadena: `con` con imagen y `sin` sin imagen ni hash."""
    n = con + sin
    return [_fila(cadena, f"{cadena}{i}", posicion=f"Carrusel principal {i}/{n}",
                  **({"imagen": f"https://x/{i}.webp"} if i <= con else {}), **kw) for i in range(1, n + 1)]


def test_el_carrusel_con_la_mitad_sin_imagen_no_avisa():
    r = ch.chequear(_dia(_carrusel("Disco", 2, 2)), "ok", {}, ["Disco"])
    assert r["listo"] and r["gdu_carrusel_sin_imagen"] == [] and r["para_el_mail"] == []


def test_una_fila_con_hash_y_sin_imagen_cuenta_con_imagen():
    datos = _dia([_fila("Disco", "a", posicion="Carrusel principal 1/1", imagen_hash=H1)])
    r = ch.chequear(datos, "ok", {H1: {"promo": "x"}}, ["Disco"])
    assert r["listo"] and r["gdu_carrusel_sin_imagen"] == []


def test_las_tres_de_gdu_casi_sin_imagen_van_en_una_sola_linea():
    datos = _dia(_carrusel("Disco", 0, 9) + _carrusel("Devoto", 1, 4) + _carrusel("Géant", 0, 1))
    r = ch.chequear(datos, "ok", {}, ["Disco", "Devoto", "Géant"])
    assert r["gdu_carrusel_sin_imagen"] == ["Disco", "Devoto", "Géant"]
    assert r["para_el_mail"] == [("Disco, Devoto y Géant: se leyó el carrusel principal, pero salió casi sin "
                                  "imágenes en las tres (el sitio cambió cómo las carga); esas campañas pueden "
                                  "estar incompletas")]
    assert "carrusel principal de Disco, Devoto, Géant salió casi sin imágenes" in r["alerta_a_ivan"]


def test_una_cadena_sin_carrusel_no_se_avisa_como_sin_imagen():
    datos = _dia([_fila("Disco", "a", posicion="Banner de portada 1")] + _carrusel("Géant", 1, 0))
    r = ch.chequear(datos, "ok", {}, ["Disco", "Géant"])
    assert r["gdu_sin_carrusel"] == ["Disco"] and r["gdu_carrusel_sin_imagen"] == []
    assert len(r["para_el_mail"]) == 1


def test_las_tres_de_gdu_sin_carrusel_van_en_una_sola_linea():
    datos = _dia([_fila(c, c, posicion="Banner de portada 1") for c in ("Disco", "Devoto", "Géant")])
    r = ch.chequear(datos, "ok", {}, ["Disco", "Devoto", "Géant"])
    assert r["gdu_sin_carrusel"] == ["Disco", "Devoto", "Géant"]
    assert len(r["para_el_mail"]) == 1 and r["para_el_mail"][0].startswith("Disco, Devoto y Géant: se leyó, pero sin")


def test_el_chequeo_sale_con_1_si_falta_algo(tmp_path, capsys):
    assert ch.main(["--dia", str(tmp_path / "no-esta.json"), "--historial", "ok"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert len(r["faltan"]) == 22 and r["faltan"][0]["motivo"] == "no hay resultado del día"


# ── El cliente de la plataforma ───────────────────────────────────────────────

class _Respuesta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Plataforma:
    """Una plataforma falsa: contesta según el método y la ruta, y anota los pedidos."""

    def __init__(self, rutas):
        self.rutas, self.pedidos = rutas, []

    def __call__(self, req, timeout=None):
        ruta = req.full_url.split("/api/v1", 1)[1]
        self.pedidos.append((req.get_method(), ruta, req.get_header("Authorization"), req.data))
        r = self.rutas.get((req.get_method(), ruta))
        if r is None:
            raise urllib.error.HTTPError(req.full_url, 404, "no", {}, io.BytesIO(b"{}"))
        if isinstance(r, Exception):
            raise r
        return _Respuesta(r if isinstance(r, bytes) else json.dumps(r).encode())


def _cliente(rutas):
    falsa = _Plataforma({("POST", "/auth/login"): {"access_token": "tok"}, **rutas})
    return pc.Plataforma("https://plataforma.falsa/api/v1", "agente@falso.test", "clave-de-mentira", falsa), falsa


def test_entra_una_vez_y_pide_con_el_token():
    p, falsa = _cliente({("GET", f"/campanas/estado?fecha={FECHA}"): {"estado": "terminada"}})
    assert p.estado(FECHA) == {"estado": "terminada"}
    assert p.estado(FECHA)["estado"] == "terminada"
    assert [x[1] for x in falsa.pedidos] == ["/auth/login", f"/campanas/estado?fecha={FECHA}",
                                             f"/campanas/estado?fecha={FECHA}"]
    assert falsa.pedidos[1][2] == "Bearer tok"


def test_esperar_hasta_que_termine_o_se_acabe_el_tiempo():
    estados = iter(["esperando", "corriendo", "terminada"])
    p, _ = _cliente({})
    p.estado = lambda fecha: {"estado": next(estados)}
    reloj = iter(range(0, 10_000, 30))
    avisos = []
    r = p.esperar(FECHA, minutos=30, reloj=lambda: next(reloj), dormir=lambda s: None,
                  avisar=lambda m, **k: avisos.append(m))
    assert r["estado"] == "terminada" and len(avisos) == 3
    p.estado = lambda fecha: {"estado": "corriendo"}
    reloj = iter(range(0, 10_000, 600))
    assert p.esperar(FECHA, minutos=30, reloj=lambda: next(reloj), dormir=lambda s: None,
                     avisar=lambda m, **k: None)["estado"] == "corriendo"
    p.estado = lambda fecha: {"estado": "sin corrida"}  # nadie la va a correr: no espera
    reloj = iter(range(0, 10_000, 30))
    assert p.esperar(FECHA, minutos=30, reloj=lambda: next(reloj), dormir=lambda s: 1 / 0,
                     avisar=lambda m, **k: None)["estado"] == "sin corrida"


def test_bajar_deja_el_dia_el_historial_las_lecturas_y_los_banners_sin_leer(tmp_path):
    p, falsa = _cliente({
        ("GET", f"/campanas/dia?fecha={FECHA}"): {"fecha": FECHA, "promos": []},
        ("GET", f"/campanas/excel?fecha={FECHA}"): b"PKexcel",
        ("GET", "/campanas/dias"): ["2026-12-03", "2026-12-04", FECHA],
        ("GET", "/campanas/dia?fecha=2026-12-03"): {"fecha": "2026-12-03"},
        ("GET", "/campanas/dia?fecha=2026-12-04"): {"fecha": "2026-12-04"},
        ("GET", "/campanas/lecturas"): {H3: {"promo": "x"}},
        ("GET", f"/campanas/banners?fecha={FECHA}"): [
            {"huella": H1, "leida": False, "guardada": True}, {"huella": H2, "leida": False, "guardada": True},
            {"huella": H3, "leida": True, "guardada": True}],
        ("GET", f"/campanas/banners/{H1}"): b"jpg1", ("GET", f"/campanas/banners/{H2}"): b"jpg2"})
    r = p.bajar(FECHA, tmp_path, dias=1, tope=1)
    assert r == {"fecha": FECHA, "dia": True, "historial": "ok", "banners_bajados": 1}
    assert (tmp_path / f"campanas_{FECHA}.xlsx").read_bytes() == b"PKexcel"
    assert sorted(x.name for x in (tmp_path / "historial").iterdir()) == ["2026-12-04.json"]
    assert (tmp_path / "banners_para_leer" / f"{H1}.jpg").read_bytes() == b"jpg1"
    assert not (tmp_path / "banners_para_leer" / f"{H3}.jpg").exists()
    assert json.loads((tmp_path / "plataforma.json").read_text(encoding="utf-8"))["historial"] == "ok"


def test_si_el_historial_falla_dos_veces_lo_dice(tmp_path):
    p, _ = _cliente({("GET", "/campanas/lecturas"): {}})
    r = p.bajar(FECHA, tmp_path)
    assert not r["dia"] and r["historial"].startswith("fallo")


def test_sin_las_variables_dice_cuales_faltan_y_nunca_muestra_la_clave(monkeypatch, capsys):
    for v in ("VIP_API", "VIP_EMAIL", "VIP_CLAVE"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("VIP_CLAVE", "clave-de-mentira")
    assert pc.main(["estado"]) == 2
    salida = capsys.readouterr().out
    assert "VIP_API" in salida and "VIP_EMAIL" in salida and "clave-de-mentira" not in salida
    p, _ = _cliente({("GET", f"/campanas/estado?fecha={FECHA}"): urllib.error.HTTPError("x", 403, "no", {}, io.BytesIO(b"sin permiso"))})
    assert pc.main(["estado", "--fecha", FECHA], plataforma=p) == 2
    assert "403" in capsys.readouterr().out
