"""Los precios de la semana en el servidor (08/12/2026): la corrida (precios_en_la_plataforma.py), lo
que guarda (almacen_precios.py) y el cliente de la rutina (plataforma_precios.py).

Sin red: scrapeo_total y la subida son falsos; el liviano, los Excel por sucursal, el veredicto y el
bloque del mail son los de verdad, cada uno en su proceso, como en el servidor. El Storage es una
carpeta y la plataforma, una falsa."""
import datetime as dt
import gzip
import io
import json
import re
import sys
import threading
import time
import urllib.error
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import almacen_precios as alm  # noqa: E402
import plataforma_precios as pp  # noqa: E402
import precios_en_la_plataforma as pe  # noqa: E402
import veredicto_scrapeo as vs  # noqa: E402

FECHA = "2026-12-14"


# ── La corrida, con scrapers falsos ───────────────────────────────────────────

def _fila(cadena, suc, sku, precio):
    return {"cadena": cadena, "sucursal_id": suc, "sucursal": suc, "sku": sku, "barcode": "77" + sku,
            "nombre": f"Producto {sku}", "marca": "M", "categoria": "C", "precio": precio, "precio_lista": None,
            "moneda": "UYU", "url": f"https://x/{sku}", "bajado": "2026-12-14T04:00:00"}


# Las filas llevan el nombre de Buscar precios, como las escribe scrapeo_total (la clave va sin espacios).
_NOMBRE_EN_LAS_FILAS = {"ZonaTecno": "Zona Tecno", "EstacionHogar": "Estación Hogar", "SuperEnCasa": "Super en Casa"}


# De GDU, una sucursal del adjunto (lo de pricing: veredicto_scrapeo.SUCURSALES_GDU_DEL_ADJUNTO) y una que
# no: desde el 29/12/2026 el lunes baja todas (van en los links) y el adjunto lleva solo las de pricing.
_SUCURSALES_GDU = {"Disco": ("105", "101"), "Devoto": ("3009", "3500")}


def _filas_de(cadena: str) -> list[dict]:
    if cadena == "GDU":
        return [_fila(c, s, str(k), 100 + k) for c in ("Disco", "Devoto") for s in _SUCURSALES_GDU[c]
                for k in range(3)]
    if cadena in ("Ta-Ta", "ElDorado"):
        return [_fila(cadena, f"{cadena} Centro", str(k), 50 + k) for k in range(2)]
    return [_fila(_NOMBRE_EN_LAS_FILAS.get(cadena, cadena), None, "1", 10)]


_RESUMEN = threading.Lock()  # dos filas de cadenas a la vez, como scrapeo_total con su resumen.json


def _scrapeo_falso(c: pe.Corrida, cadena: str, rc: int, log: Path, demora: float = 0) -> int:
    """Lo que dejaría scrapeo_total.py: el JSONL comprimido (como con SCRAPEO_JSONL_GZ=1), su entrada
    en resumen.json y unas líneas de log, de a una con una pausa (para ver que no se mezclan)."""
    assert c.env["SCRAPEO_JSONL_GZ"] == "1"
    filas = _filas_de(cadena)
    with log.open("ab") as f:
        for linea in (f"INFO === {cadena} ===", f"INFO {cadena}: {len(filas)} filas"):
            f.write(f"{linea}\n".encode())
            f.flush()
            time.sleep(demora)
    if rc != 0:
        return rc
    with gzip.open(c.trabajo / f"{cadena}.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in filas))
    n = len({x["sku"] for x in filas})
    with _RESUMEN:
        resumen = json.loads((c.trabajo / "resumen.json").read_text(encoding="utf-8")) \
            if (c.trabajo / "resumen.json").exists() else {}
        resumen[cadena] = {"filas": len(filas), "total_reportado": n, "estado": "terminó", "error": None, "segundos": 1,
                           "limitada": False, "cobertura": {"unidad": "productos", "referencia": "prueba",
                                                             "publica": n, "vistos": n, "con_precio": n},
                           "sucursales": {}, "fallidos": [], "fallidos_total": 0, "fin": None, "extra": {}}
        (c.trabajo / "resumen.json").write_text(json.dumps(resumen), encoding="utf-8")
    return 0


@pytest.fixture
def falsos(monkeypatch):
    """Corrida.correr con scrapeo_total y subir_precios falsos; lo demás, de verdad. Anota las llamadas."""
    llamadas, codigos, demoras, tiempos = [], {}, {}, {}
    real = pe.Corrida.correr

    def correr(self, args, tope_s, salida=None):
        llamadas.append((Path(args[0]).name, args[1:], tope_s))
        if args[0].endswith("scrapeo_total.py"):
            cadena = args[args.index("--cadenas") + 1]
            inicio = time.monotonic()
            rc = _scrapeo_falso(self, cadena, codigos.get(cadena, 0), salida, demoras.get(cadena, 0))
            tiempos[cadena] = (inicio, time.monotonic())
            return rc
        if args[0].endswith("subir_precios.py"):
            destino = Path(args[args.index("--destino") + 1])
            indice = json.loads((destino / "indice.json").read_text(encoding="utf-8"))
            url = "https://storage.prueba/x.xlsx?X-Amz-Date=20261214T070000Z&X-Amz-Expires=604800&X-Amz-Signature=ab"
            links = {"fecha": FECHA, "descargar_todo": "https://core.prueba/descargas/precios?m=y",
                     "aviso_descargar_todo": "Cada «Descargar todo» baja unos 1 MB.",
                     "archivos": [{**a, "url": url} for a in indice["archivos"]],
                     "cadenas": indice["cadenas"], "faltan": indice["faltan"]}
            if pe.de.hay_drive(self.env):  # lo que deja subir_precios.py con el Drive del Escuadrón bien
                links.update({"destino": "drive", "descargar_todo": None, "aviso_descargar_todo": None,
                              "drive": {"carpeta": "https://drive.google.com/drive/folders/semana", "semanas": 12,
                                        "hasta": "2027-03-08", "liviano": None},
                              "archivos": [{**a, "url": f"https://drive.google.com/uc?export=download&id={i}"}
                                           for i, a in enumerate(indice["archivos"])]})
            (destino / "links.json").write_text(json.dumps(links), encoding="utf-8")
            return 0
        if args[0].endswith("verificar_precios.py"):
            # El control de precios consulta los sitios: el de mentira deja lo que dejaría si todo da igual,
            # un producto por cadena bajada (o falla, si la prueba lo pide).
            if codigos.get("control"):
                return codigos["control"]
            carpeta = Path(args[args.index("--dir") + 1])
            bajadas = {p.name.split(".")[0] for p in carpeta.glob("*.jsonl.gz")}
            conteo = {"muestra": 1, "igual": 1, "distinto": 0, "no_aparece": 0, "no_cargado": 0, "sin_respuesta": 0}
            (carpeta / "verificacion_precios.json").write_text(json.dumps(
                {"cadenas": {c: conteo if c in bajadas else {**conteo, "muestra": 0, "igual": 0} for c in vs.CADENAS},
                 "productos": []}), encoding="utf-8")
            return 0
        return real(self, args, tope_s, salida)
    monkeypatch.setattr(pe.Corrida, "correr", correr)
    return llamadas, codigos, demoras, tiempos


class _ConStorage(alm.AlmacenLocal):
    hay_storage = True


@pytest.fixture(autouse=True)
def _feed_de_tienda_sin_red(monkeypatch, tmp_path):
    """El catálogo de la competencia (catalogo_competencia.py, de verdad, en su proceso) arma las secciones con
    un feed de Tienda chiquito de un archivo: nunca baja el de verdad."""
    feed = tmp_path / "feed_tienda.csv"
    feed.write_text("id;title;price;sale_price;image_link;brand;google_product_category\n"
                    "1;Producto uno;UYU 10;;;M;Almacén > Galletas\n2;Producto dos;UYU 10;;;M;Almacén > Galletas\n",
                    encoding="utf-8")
    monkeypatch.setenv("CATALOGO_TI_ARCHIVO", str(feed))


@pytest.fixture(autouse=True)
def _sin_drive_del_entorno(monkeypatch):
    """Sin el permiso del Drive del Escuadrón en el entorno (como en el CI), salvo la prueba que lo pone."""
    monkeypatch.delenv("DRIVE_ESCUADRON_REFRESH_TOKEN", raising=False)


def test_con_el_drive_sube_aunque_no_haya_storage_y_el_mail_lleva_la_carpeta(falsos, tmp_path, monkeypatch):
    # Ivan (29/12/2026): los Excel de los lunes, al Drive del Escuadrón. Con el permiso en Render, la subida
    # corre aunque falte la clave del Storage, con el liviano, y el bloque del mail lleva la carpeta del Drive.
    monkeypatch.setenv("DRIVE_ESCUADRON_REFRESH_TOKEN", "permiso")
    monkeypatch.setenv("DRIVE_ESCUADRON_CLIENT_ID", "cliente")
    monkeypatch.setenv("DRIVE_ESCUADRON_CLIENT_SECRET", "secreto")
    llamadas = falsos[0]
    almacen = alm.AlmacenLocal(tmp_path / "storage")
    trabajo = tmp_path / "trabajo"
    estado = pe.correr(FECHA, trabajo, almacen)
    subida = next(x for x in llamadas if x[0] == "subir_precios.py")
    assert subida[1][:2] == ["--destino", str(trabajo / "excel")]
    assert subida[1][2:] == ["--liviano", str(trabajo / f"Precios competencia {FECHA} (resumen).xlsx")]
    log = (trabajo / "corrida.log").read_text(encoding="utf-8")
    assert "=== Subida al Drive del Escuadrón" in log and "Sin subida" not in log
    assert estado["drive"] == "ok" and estado["carpeta_drive"] == "https://drive.google.com/drive/folders/semana"
    # 21: Electrohogar no se baja desde el servidor desde el 29/12/2026 (NO_DESDE_EL_SERVIDOR).
    assert estado["avisos"] == [pe.SIN_STORAGE_CON_DRIVE] and estado["links"] == 21
    bloque = almacen.leer(alm.clave(FECHA, "archivos")).decode("utf-8")
    assert "**[📁 La carpeta de la semana en Drive](https://drive.google.com/drive/folders/semana)**" in bloque
    assert "Descargar todo" not in bloque
    veredicto = almacen.leer_json(alm.clave(FECHA, "veredicto"))
    assert veredicto["entrega"]["subida"] == {"estado": "ok", "links": 21, "destino": "Drive del Escuadrón"}


def test_lo_que_dice_el_estado_del_drive():
    assert pe.como_le_fue_al_drive({"destino": "drive"}, True) == "ok"
    assert pe.como_le_fue_al_drive({"destino": "storage", "drive_error": "SinPermiso: Drive contestó 400 "
                                    "(invalid_grant)"}, True) == \
        "falló (SinPermiso: Drive contestó 400 (invalid_grant)): los links fueron al Storage"
    assert pe.como_le_fue_al_drive({"destino": "storage"}, False) == "sin conectar"
    assert pe.como_le_fue_al_drive({}, True) == "no se subió"


def test_la_corrida_entera_deja_lo_mismo_que_la_nube_y_borra_lo_pesado(falsos, tmp_path):
    llamadas = falsos[0]
    almacen = alm.AlmacenLocal(tmp_path / "storage")
    trabajo = tmp_path / "trabajo"
    estado = pe.correr(FECHA, trabajo, almacen)

    assert estado["estado"] == "terminada" and estado["storage"] == "sin storage"
    # Desde el 29/12/2026, los lunes el scrapeo total: las 20 que se bajan desde el servidor (Super en
    # Casa y Electrohogar no dejan entrar al servidor).
    assert len(vs.DEL_LUNES) == 20 and "SuperEnCasa" not in vs.DEL_LUNES and "Electrohogar" not in vs.DEL_LUNES
    assert estado["cadenas"] == {c: "ok" for c in vs.DEL_LUNES}
    assert [x[0] for x in llamadas] == ["scrapeo_total.py"] * len(vs.DEL_LUNES) + [
        "scrapeo_liviano.py", "verificar_precios.py", "scrapeo_por_sucursal.py", "veredicto_scrapeo.py",
        "archivos_del_mail.py", "catalogo_competencia.py"]
    assert estado["pasos"]["liviano"]["rc"] == 0 and estado["pasos"]["por_sucursal"]["rc"] == 0
    # El control de precios, con su tope, antes de los Excel por cadena; el veredicto lo lee.
    control = next(x for x in llamadas if x[0] == "verificar_precios.py")
    assert control[1] == ["--dir", str(trabajo)] and control[2] <= pe.TOPE_CONTROL_MIN * 60
    assert estado["pasos"]["control"]["rc"] == 0
    # corrida.log y cadenas.tsv como los del .sh: el veredicto los lee sin cambios.
    log = (trabajo / "corrida.log").read_text(encoding="utf-8")
    # Sus 100 minutos, sin pasarse de lo que le queda a la corrida antes de lo que se guarda para el final.
    assert re.search(r"^=== GDU \d\d:\d\d:\d\d \(tope 93m\)$", log, re.M)
    assert "=== Sin subida: no hay clave del Storage" in log and "=== Excel liviano" in log
    assert sorted(x.split("\t")[:2] for x in (trabajo / "cadenas.tsv").read_text().splitlines()) == \
        sorted([c, "0"] for c in vs.DEL_LUNES)
    veredicto = almacen.leer_json(alm.clave(FECHA, "veredicto"))
    assert [r["cadena"] for r in veredicto["cadenas"]] == vs.DEL_LUNES
    assert veredicto["entrega"]["subida"] == {"estado": "sin clave"}
    assert veredicto["entrega"]["liviano"] == {"estado": "ok"}
    # Los links son el total: Disco y Devoto (Géant no tiene filas acá) con todas sus sucursales, Ta-Ta,
    # El Dorado y las otras 17 (acá, una fila sin sucursal cada una; Electrohogar no, desde el 29/12/2026).
    assert veredicto["entrega"]["excel_por_sucursal"]["archivos"] == 21
    assert veredicto["entrega"]["excel_por_sucursal"]["faltan"] == ["Géant"]
    assert veredicto["entrega"]["control_de_precios"] == {"estado": "ok", "cadenas": len(vs.DEL_LUNES)}
    assert all(r["linea"].endswith("; precios iguales a la web: 1 de 1")
               for r in veredicto["cadenas"] if r["resultado"] == vs.COMPLETA)
    # El resumen y el liviano (el adjunto: solo lo de pricing), guardados; sin subida no hay links ni bloque
    # del mail. De GDU, solo la sucursal de pricing de Disco y la de Devoto.
    resumen = almacen.leer_json(alm.clave(FECHA, "resumen"))
    assert resumen["total_productos"] == 3 + 3 + 2 + 2 and resumen["fallaron"] == []
    assert resumen["solo_pricing"] and resumen["sucursales"] == {"Disco": 1, "Devoto": 1, "Ta-Ta": 1, "ElDorado": 1}
    assert estado["total_productos"] == 10 and estado["filas_links"] == 12 + 2 + 2 + 17
    assert almacen.leer(alm.clave(FECHA, "liviano"))[:2] == b"PK"
    assert almacen.leer(alm.clave(FECHA, "links")) is None and almacen.leer(alm.clave(FECHA, "archivos")) is None
    assert estado["guardados"] == ["resumen", "veredicto", "liviano"] and estado["avisos"] == [pe.SIN_STORAGE]
    assert almacen.leer_json(alm.clave(FECHA, "estado"))["estado"] == "terminada"
    # Lo pesado ya no está: ni los JSONL ni los Excel por cadena.
    assert not list(trabajo.glob("*.jsonl*")) and not list((trabajo / "excel").glob("*.xlsx"))
    # El catálogo de la competencia (pizarra del Escuadrón, tarjeta 3), con los JSONL antes de borrarlos y en el
    # mismo Storage: Disco, Devoto, Ta-Ta, El Dorado y las otras 17, cada producto con su código y su link.
    assert estado["catalogo"]["estado"] == "ok" and estado["catalogo"]["cadenas"] == 21
    assert estado["pasos"]["catalogo"]["rc"] == 0 and "=== Catálogo de la competencia" in log
    from app.services import catalogo_competencia as cat
    indice = almacen.leer_json(cat.clave_indice(FECHA))
    assert indice["cadenas"]["Disco"]["sucursal"] == "105" and indice["cadenas"]["Disco"]["productos"] == 3
    disco = cat.de_gzip(almacen.leer(cat.clave_seccion(FECHA, "Almacén", "Disco")))
    assert disco["productos"][0][cat.C_CODIGO] == "0" and disco["productos"][0][cat.C_LINK] == "https://x/0"


@pytest.mark.parametrize("como", [{"cadenas": ["LOi"]}, {"limite_paginas": 1}])
def test_una_corrida_parcial_o_para_probar_no_toca_el_catalogo(falsos, tmp_path, como):
    llamadas = falsos[0]
    almacen = alm.AlmacenLocal(tmp_path / "storage")
    estado = pe.correr(FECHA, tmp_path / "trabajo", almacen, **como)
    assert "catalogo_competencia.py" not in [x[0] for x in llamadas]
    assert estado["catalogo"] == {"estado": "no se armó"} and not almacen.listar("catalogo/")


def test_lo_del_catalogo_en_el_estado():
    assert pe.como_quedo_el_catalogo(None, None) == {"estado": "no se armó"}
    assert pe.como_quedo_el_catalogo(None, {"rc": 124}) == {"estado": "falló", "motivo": "pasó su tope"}
    falla = pe.como_quedo_el_catalogo({"error": "OSError en x.py:3"}, {"rc": 1})
    assert falla == {"estado": "falló", "motivo": "OSError en x.py:3"}
    ok = pe.como_quedo_el_catalogo({"cadenas": {"Disco": {}}, "archivos": 3, "mb": 0.1, "con_tienda": True,
                                    "anterior": None}, {"rc": 0})
    assert ok == {"estado": "ok", "cadenas": 1, "archivos": 3, "mb": 0.1, "con_tienda": True, "anterior": None}


def test_el_resumen_y_el_liviano_se_guardan_apenas_estan(falsos, monkeypatch, tmp_path):
    """Si lo que sigue no llega (el tope, un reinicio, un error), lo esencial para el mail ya quedó."""
    almacen = alm.AlmacenLocal(tmp_path / "storage")
    antes = pe.Corrida.correr

    def correr(self, args, tope_s, salida=None):
        if args[0].endswith("scrapeo_por_sucursal.py"):
            raise RuntimeError("se cortó")
        return antes(self, args, tope_s, salida)
    monkeypatch.setattr(pe.Corrida, "correr", correr)
    with pytest.raises(RuntimeError):
        pe.correr(FECHA, tmp_path / "trabajo", almacen)
    assert almacen.leer_json(alm.clave(FECHA, "resumen"))["total_productos"] == 10
    assert almacen.leer(alm.clave(FECHA, "liviano"))[:2] == b"PK"
    assert almacen.leer(alm.clave(FECHA, "veredicto")) is None


def test_si_el_control_de_precios_no_se_puede_hacer_lo_demas_sigue_y_el_veredicto_lo_dice(falsos, tmp_path):
    codigos = falsos[1]
    codigos["control"] = 124   # pasó su tope
    trabajo = tmp_path / "trabajo"
    estado = pe.correr(FECHA, trabajo, alm.AlmacenLocal(tmp_path / "storage"))
    assert estado["pasos"]["control"]["rc"] == 124 and estado["estado"] == "terminada"
    assert estado["pasos"]["por_sucursal"]["rc"] == 0 and "veredicto" in estado["guardados"]
    assert "!!! no se pudo hacer el control de precios (ver control_de_precios.log)" in \
        (trabajo / "corrida.log").read_text(encoding="utf-8")
    veredicto = pe._leer_json(trabajo / "veredicto.json")
    assert veredicto["entrega"]["control_de_precios"] == {"estado": "falló"}
    # Sin el control, el veredicto es el de siempre: ni motivos de precios ni «iguales a la web».
    assert not any(m["tipo"] == "precio_web" for r in veredicto["cadenas"] for m in r["motivos"])
    assert all("precios iguales" not in r["linea"] for r in veredicto["cadenas"])


def test_con_la_clave_sube_los_excel_y_guarda_los_links_y_el_bloque_del_mail(falsos, tmp_path):
    almacen = _ConStorage(tmp_path / "storage")
    estado = pe.correr(FECHA, tmp_path / "trabajo", almacen)
    assert estado["storage"] == "ok" and estado["links"] == 21 and estado["pasos"]["subida"]["rc"] == 0
    assert estado["guardados"] == ["resumen", "veredicto", "links", "archivos", "liviano"]
    bloque = almacen.leer(alm.clave(FECHA, "archivos")).decode("utf-8")
    assert bloque.startswith("### 📥 Los archivos") and "Descargar todo" in bloque
    veredicto = almacen.leer_json(alm.clave(FECHA, "veredicto"))
    assert veredicto["entrega"]["subida"] == {"estado": "ok", "links": 21}
    # Desde el 29/12/2026 los links son el total (también LOi y FarmaShop), y el bloque dice qué es cada cosa.
    assert "**LOi**" in bloque and "**FarmaShop**" in bloque
    assert "- **El adjunto** (el Excel liviano): solo las sucursales de pricing" in bloque
    assert "- **Los links** (abajo): el scrapeo total" in bloque and "Super en Casa" in bloque


def test_las_que_esperan_al_sitio_van_en_otra_fila_y_los_logs_no_se_mezclan(falsos, tmp_path):
    llamadas, _, demoras, tiempos = falsos
    demoras.update({"GDU": 0.15, "FarmaShop": 0.1})
    trabajo = tmp_path / "trabajo"
    # Las 22, como una corrida a mano (los lunes son tres, ninguna de la otra fila).
    estado = pe.correr(FECHA, trabajo, alm.AlmacenLocal(tmp_path / "storage"), cadenas=vs.CADENAS)
    assert estado["cadenas"] == {c: "ok" for c in vs.CADENAS}  # en el orden de siempre
    assert tiempos["FarmaShop"][0] < tiempos["GDU"][1]  # FarmaShop arrancó antes de que terminara GDU
    tramos, topes, _, _ = vs.partir_log((trabajo / "corrida.log").read_text(encoding="utf-8").splitlines())
    assert sorted(tramos) == sorted(vs.CADENAS) and topes["FarmaShop"] == "90m"
    for cadena, lineas in tramos.items():  # cada cadena, con su log y nada más
        assert lineas == [f"INFO === {cadena} ===", f"INFO {cadena}: {len(_filas_de(cadena))} filas"], cadena
    veredicto = {x["cadena"]: x for x in pe._leer_json(trabajo / "veredicto.json")["cadenas"]}
    assert all(x["rc"] == 0 for x in veredicto.values())


def test_una_que_pasa_su_tope_y_las_que_no_llegan_las_dice_el_veredicto(falsos, tmp_path):
    llamadas, codigos, _, _ = falsos
    codigos["GDU"] = 124
    minutos = iter(range(0, 10_000, 20))  # cada vez que se mira el reloj, 20 minutos más
    estado = pe.correr(FECHA, tmp_path / "trabajo", alm.AlmacenLocal(tmp_path / "storage"), tope_min=170,
                       reserva_min=45, reloj=lambda: next(minutos) * 60, en_paralelo=(), cadenas=vs.CADENAS)
    assert estado["cadenas"]["GDU"] == "pasó su tope"
    faltaron = [c for c, x in estado["cadenas"].items() if x == "no corrió"]
    assert faltaron == vs.CADENAS[6:]  # a la séptima ya no quedaba tiempo (se guardan 45 minutos para el final)
    # Cada cadena con su tope, sin pasarse de lo que le queda a la corrida.
    topes = [t // 60 for (n, _, t) in llamadas if n == "scrapeo_total.py"]
    assert topes == [100, 30, 45, 20, 25, 5]
    veredicto = {x["cadena"]: x for x in pe._leer_json(tmp_path / "trabajo" / "veredicto.json")["cadenas"]}
    assert veredicto["GDU"]["resultado"] == vs.HAY_QUE_ARREGLAR and "pasó su tope (100 min)" in veredicto["GDU"]["linea"]
    assert all(veredicto[c]["resultado"] == vs.NO_CORRIO for c in faltaron)
    log = (tmp_path / "trabajo" / "corrida.log").read_text(encoding="utf-8")
    assert "!!! GDU pasó su tope (100m)" in log and f"=== {faltaron[0]}: no corrió" in log
    assert estado["estado"] == "terminada"  # lo que salió se entrega igual


def test_si_la_corrida_falla_queda_el_estado_sin_el_texto_del_error(monkeypatch, tmp_path, capsys):
    almacen = alm.AlmacenLocal(tmp_path)
    monkeypatch.setattr(alm, "abrir", lambda: almacen)

    def falla(*_a, **_k):
        raise RuntimeError("https://secreto.storage.test/clave")
    monkeypatch.setattr(pe, "correr", falla)
    assert pe.main(["--fecha", FECHA, "--intento", "2"]) == 1
    estado = almacen.leer_json(alm.clave(FECHA, "estado"))
    assert estado["estado"] == "fallo" and estado["error"].startswith("RuntimeError") and estado["intento"] == 2
    assert "secreto" not in json.dumps(estado) and "secreto" not in capsys.readouterr().out


def test_los_topes_son_los_del_sh_y_estan_todas_las_cadenas():
    sh = (SCRIPTS / "precios_de_la_semana.sh").read_text(encoding="utf-8")
    todas = re.search(r'^TODAS="([^"]+)"', sh, re.M).group(1).split()
    assert list(pe.TOPES_MIN) == todas == vs.CADENAS
    del_sh = dict(re.findall(r"(\S+)\) echo (\d+)m ;;", sh))
    for cadena, minutos in pe.TOPES_MIN.items():
        esperado = int(del_sh.get(cadena, del_sh.get("*", 20)))
        if cadena == "GDU":
            assert minutos > esperado  # en el servidor el procesador es poco: tarda más que en la nube
        else:
            assert minutos == esperado, cadena
    assert pe.TOPE_MIN == 180 - 10  # el de la API (PRECIOS_SEMANA_TOPE_MIN), menos el margen para guardar
    assert 0 < pe.RESERVA < 1


def test_cada_paso_sin_bufer_con_los_jsonl_comprimidos_y_lo_temporal_adentro(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    env = pe.entorno(tmp_path)
    assert env["PYTHONUNBUFFERED"] == "1" and env["SCRAPEO_JSONL_GZ"] == "1"
    assert env["TMPDIR"] == env["TEMP"] == env["TMP"] == str(tmp_path / "tmp") and (tmp_path / "tmp").is_dir()
    assert env["DATABASE_URL"].startswith("postgresql+asyncpg://relleno")  # sin base de verdad
    if sys.platform != "win32":
        assert env["TZ"] == "<-03>3"


# ── El Storage ────────────────────────────────────────────────────────────────

def test_las_claves_solo_salen_de_una_fecha_y_la_lista(tmp_path):
    assert alm.clave(FECHA, "veredicto") == "semana/2026-12-14/veredicto.json"
    assert alm.clave(FECHA, "liviano") == "semana/2026-12-14/liviano.xlsx"
    for fecha, que in (("../../etc", "estado"), ("2026-13-40", "estado"), (FECHA, "../x"), (FECHA, "corrida.log")):
        with pytest.raises(ValueError):
            alm.clave(fecha, que)
    local = alm.AlmacenLocal(tmp_path)
    for mala in ("semana/../../fuera.json", "otra/2026-12-14/estado.json", "semana/2026-12-14/../x.json"):
        with pytest.raises(ValueError):
            local.guardar(mala, b"x")
    local.guardar_json(alm.clave(FECHA, "estado"), {"estado": "terminada"})
    assert local.leer_json(alm.clave(FECHA, "estado")) == {"estado": "terminada"}
    assert alm.semanas(local) == [FECHA] and local.leer(alm.clave(FECHA, "resumen")) is None


def test_lo_viejo_se_borra_un_anio_y_el_liviano_a_las_5_semanas(tmp_path):
    hoy = dt.date(2026, 12, 14)
    claves = ["semana/2025-12-08/veredicto.json", "semana/2025-12-22/veredicto.json",
              "semana/2026-11-02/liviano.xlsx", "semana/2026-11-16/liviano.xlsx", "semana/2026-11-02/resumen_semana.json"]
    assert alm.a_borrar(claves, hoy) == ["semana/2025-12-08/veredicto.json", "semana/2026-11-02/liviano.xlsx"]
    local = alm.AlmacenLocal(tmp_path)
    for k in claves:
        local.guardar(k, b"x")
    assert alm.limpiar(local, hoy) == 2 and len(local.listar()) == 3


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
                return [{"Contents": [{"Key": k} for k in sorted(objetos) if k.startswith(Prefix)]}]
        return P()

    def delete_object(self, Bucket, Key):
        self.objetos.pop(Key)


def test_el_storage_va_a_su_propio_bucket_y_lo_crea_la_primera_vez(monkeypatch):
    monkeypatch.delenv("PRECIOS_PLATAFORMA_S3_BUCKET", raising=False)
    s3 = _S3Falso()
    a = alm.AlmacenS3(s3)
    assert a.bucket == "precios-plataforma" != "precios-semana"  # el de los Excel se vacía cada lunes
    assert a.hay_storage and a.leer(alm.clave(FECHA, "estado")) is None and a.listar() == []
    a.guardar_json(alm.clave(FECHA, "estado"), {"estado": "corriendo"})
    assert s3.existe and a.leer_json(alm.clave(FECHA, "estado")) == {"estado": "corriendo"}
    assert alm.semanas(a) == [FECHA]


def test_sin_la_clave_va_a_una_carpeta(monkeypatch, tmp_path):
    for v in alm.VARIABLES:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("PRECIOS_CARPETA_LOCAL", str(tmp_path))
    a = alm.abrir()
    assert isinstance(a, alm.AlmacenLocal) and not a.hay_storage and a.carpeta == tmp_path


# ── El cliente de la rutina ───────────────────────────────────────────────────

class _Respuesta:
    def __init__(self, datos: bytes):
        self.datos = datos

    def read(self):
        return self.datos

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Plataforma:
    def __init__(self, rutas):
        self.rutas, self.pedidos = rutas, []

    def __call__(self, req, timeout=None):
        ruta = req.full_url.split("/api/v1", 1)[1]
        self.pedidos.append((req.get_method(), ruta, req.get_header("User-agent")))
        r = self.rutas.get((req.get_method(), ruta))
        if r is None:
            raise urllib.error.HTTPError(req.full_url, 404, "no", {}, io.BytesIO(b"{}"))
        if isinstance(r, Exception):
            raise r
        return _Respuesta(r if isinstance(r, bytes) else json.dumps(r).encode())


def _cliente(rutas):
    falsa = _Plataforma({("POST", "/auth/login"): {"access_token": "tok"}, **rutas})
    return pp.PlataformaPrecios("https://plataforma.falsa/api/v1", "agente@falso.test", "clave", falsa), falsa


def test_bajar_deja_lo_mismo_que_dejaba_la_nube(tmp_path):
    p, falsa = _cliente({
        ("GET", f"/precios-semana/estado?fecha={FECHA}"): {"estado": "terminada"},
        ("GET", f"/precios-semana/resumen?fecha={FECHA}"): {"total_productos": 3},
        ("GET", f"/precios-semana/veredicto?fecha={FECHA}"): {"codigo": 0},
        ("GET", f"/precios-semana/links?fecha={FECHA}"): {"archivos": []},
        ("GET", f"/precios-semana/archivos?fecha={FECHA}"): "### 📥 Los archivos\n".encode("utf-8"),
        ("GET", f"/precios-semana/liviano?fecha={FECHA}"): b"PKliviano"})
    r = p.bajar(FECHA, tmp_path)
    assert r == {"fecha": FECHA, "estado": "terminada", "bajados": ["resumen", "veredicto", "links", "archivos", "liviano"],
                 "faltan": []}
    assert json.loads((tmp_path / "resumen_semana.json").read_text(encoding="utf-8")) == {"total_productos": 3}
    assert json.loads((tmp_path / "excel" / "links.json").read_text(encoding="utf-8")) == {"archivos": []}
    assert (tmp_path / "archivos.md").read_text(encoding="utf-8").startswith("### 📥")
    assert (tmp_path / f"Precios competencia {FECHA} (resumen).xlsx").read_bytes() == b"PKliviano"
    assert json.loads((tmp_path / "plataforma.json").read_text(encoding="utf-8"))["corrida"] == {"estado": "terminada"}
    assert {x[2] for x in falsa.pedidos} == {"escuadron-lechuza-valentina-precios"}


def test_sin_la_subida_baja_lo_que_hay_y_dice_que_falta(tmp_path):
    p, _ = _cliente({("GET", f"/precios-semana/estado?fecha={FECHA}"): {"estado": "terminada"},
                     ("GET", f"/precios-semana/liviano?fecha={FECHA}"): b"PKliviano"})
    r = p.bajar(FECHA, tmp_path)
    assert r["bajados"] == ["liviano"] and r["faltan"] == ["resumen", "veredicto", "links", "archivos"]
    assert pp.main(["bajar", "--destino", str(tmp_path / "otra"), "--fecha", FECHA], plataforma=p) == 3


def test_esperar_hasta_que_termine():
    p, _ = _cliente({})
    estados = iter(["esperando", "corriendo", "terminada"])
    p.estado = lambda fecha: {"estado": next(estados)}
    reloj = iter(range(0, 10_000, 60))
    r = p.esperar(FECHA, minutos=25, reloj=lambda: next(reloj), dormir=lambda s: None, avisar=lambda m, **k: None)
    assert r["estado"] == "terminada"
    p.estado = lambda fecha: {"estado": "corriendo"}
    assert pp.main(["esperar", "--fecha", FECHA, "--minutos", "0"], plataforma=p) == 3


def test_los_pedidos_del_veredicto_del_servidor_van_al_cuaderno(tmp_path):
    r = {"cadena": "Ta-Ta", "resultado": vs.HAY_QUE_ARREGLAR, "linea": "bajó 90 de 100", "motivos": [],
         "log": ["INFO algo"], "reproducir": vs.reproducir("Ta-Ta"), "cobertura": {"publica": 100, "vistos": 90},
         "sucursales": {}, "filas": 90}
    veredicto = tmp_path / "veredicto.json"
    veredicto.write_text(json.dumps({"fecha": FECHA, "codigo": 1, "preparacion": None,
                                     "cadenas": [r, {"cadena": "GDU", "resultado": vs.COMPLETA}]}), encoding="utf-8")
    cuaderno = tmp_path / "cuaderno" / "soporte"
    assert pp.main(["pedidos", "--veredicto", str(veredicto), "--carpeta", str(cuaderno)]) == 0
    pedido = cuaderno / f"{FECHA}-ta-ta.md"
    assert pedido.is_file() and "bajó 90 de 100" in pedido.read_text(encoding="utf-8")
    assert pp.pedidos(veredicto, cuaderno) == [f"{FECHA}-ta-ta.md: ya tenía el 14/12 (abierto)"]  # no se duplica
    malo = tmp_path / "malo.json"
    malo.write_text("{}", encoding="utf-8")
    assert pp.main(["pedidos", "--veredicto", str(malo), "--carpeta", str(cuaderno)]) == 2


def test_sin_las_variables_dice_cuales_faltan_y_nunca_muestra_la_clave(monkeypatch, capsys):
    for v in ("VIP_API", "VIP_EMAIL", "VIP_CLAVE"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("VIP_CLAVE", "clave-de-mentira")
    assert pp.main(["estado"]) == 2
    salida = capsys.readouterr().out
    assert "VIP_API" in salida and "VIP_EMAIL" in salida and "clave-de-mentira" not in salida


def test_con_base_viva_0_los_lunes_no_se_siembra_la_base_viva():
    """El interruptor de la base viva (app/services/base_viva.encendida) también apaga su paso de los lunes."""
    assert pe.base_viva_encendida({}) and pe.base_viva_encendida({"BASE_VIVA": "1"})
    assert not pe.base_viva_encendida({"BASE_VIVA": "0"}) and not pe.base_viva_encendida({"BASE_VIVA": "off"})
    fuente = (SCRIPTS / "precios_en_la_plataforma.py").read_text(encoding="utf-8")
    assert "base_viva_encendida(c.env)" in fuente
