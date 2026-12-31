"""«Precio sin cambios desde», donde la cadena no publica el stock (31/12/2026).

Santiago, de pricing (30/12/2026): «si tomo de referencia algo que hace tiempo ya no se vende y su precio quedó
congelado, me guío mal». Ivan (31/12/2026): primero «Disponible»; donde la cadena no publica el stock (GDU, Super en
Casa, Sodimac y LOi, que es un «sí» implícito), «Precio sin cambios desde <fecha>»: en GDU, el lastUpdatedDate de su
API de precios; en las otras tres, nuestra historia (historia_precios.py), en el Drive y nunca en la base.

Sin internet y sin el Drive de verdad: la API de GDU con registros hechos a mano, el Drive de mentira del almacén
(almacen.EnMemoria) y los Excel armados con el código de verdad.
"""
import gzip
import json
import sys
from datetime import date, datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.services import almacen
from app.services.scraper import gdu_rest as gdu
from app.services.scraper.adapters import SI, SIN_DATO

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import historia_precios as hp  # noqa: E402
import scrapeo_liviano as sl  # noqa: E402
import scrapeo_por_sucursal as sps  # noqa: E402
import scrapeo_total as st  # noqa: E402

LUNES_1, LUNES_2, LUNES_3 = date(2027, 1, 4), date(2027, 1, 11), date(2027, 1, 18)


@pytest.fixture(autouse=True)
def _sin_drive():
    """Ninguna prueba toca el Drive de verdad (esta PC puede tener el permiso de autorizar_drive.py)."""
    almacen.usar(None)
    yield
    almacen.olvidar()


# ── GDU: la fecha la da su API ────────────────────────────────────────────────

@pytest.mark.parametrize("valor, esperado", [
    ("2026-03-28T08:49:48.0042113+00:00", "2026-03-28"),
    ("2026-03-28T01:49:48.0042113+00:00", "2026-03-27"),   # de madrugada en UTC es el día anterior en Montevideo
    ("2026-12-07T09:47:25.780949+00:00", "2026-12-07"),
    ("2026-12-07T02:59:59Z", "2026-12-06"),
    ("2026-12-07T03:00:00Z", "2026-12-07"),
    ("2026-12-07T00:30:00-03:00", "2026-12-07"),            # ya en hora de Montevideo
    ("2026-12-07T05:30:00+05:30", "2026-12-06"),            # un huso con minutos (sin el atajo)
    ("0001-01-01T00:00:00+00:00", None),                    # de relleno
    (None, None), ("", None), ("ayer", None), (20261207, None),
])
def test_la_fecha_de_gdu_va_en_hora_de_montevideo(valor, esperado):
    assert gdu.fecha_uy(valor) == esperado


def test_gdu_precio_desde_es_el_ultimo_toque_o_el_alta():
    assert gdu.precio_desde({"dateCreated": "2025-12-12T12:49:30+00:00",
                             "lastUpdatedDate": "2026-03-28T08:49:48+00:00"}) == "2026-03-28"
    assert gdu.precio_desde({"dateCreated": "2025-12-12T12:49:30+00:00", "lastUpdatedDate": None}) == "2025-12-12"
    assert gdu.precio_desde({}) is None


def _precio_gdu(pl, pid, normal, actual, tocado):
    return {"priceListId": pl, "productId": pid, "price": {"currentPrice": actual, "normalPrice": normal},
            "accountId": "gdu", "dateCreated": "2025-08-11T19:49:25.1664413+00:00", "lastUpdatedDate": tocado}


def test_cada_fila_de_gdu_lleva_la_fecha_de_su_sucursal(tmp_path):
    """La misma API de siempre (la que ya se pide): cada sucursal con su fecha; la lista de la tarjeta (_YA) no."""
    crudos = [_precio_gdu("105", "400204", 99.0, 99.0, "2026-03-28T08:49:48.0042113+00:00"),
              _precio_gdu("3009", "400204", 105.0, 99.0, "2026-12-07T09:47:25.8042738+00:00"),
              _precio_gdu("105_YA", "400204", 90.0, 90.0, "2026-01-30T22:50:20.25+00:00")]
    meta = {"105": {"nombre": "Disco Fresh Market Parada 5", "cadena": "Disco"},
            "3009": {"nombre": "Devoto Fresh Market Punta del Este", "cadena": "Devoto"}}
    out = []
    gdu._parse_prices(crudos, {"400204": "Leche"}, {"400204": None}, {"400204": None}, meta, out)
    assert {(r.sucursal_id, r.precio_desde) for r in out} == {("105", "2026-03-28"), ("3009", "2026-12-07")}
    salida = st.Salida(tmp_path, "GDU")
    for r in out:
        salida.fila(**st._fila(r))
    salida.cerrar()
    filas = [json.loads(x) for x in salida.ruta.read_text(encoding="utf-8").splitlines()]
    assert {(f["sucursal_id"], f["precio_desde"], f["disponible"]) for f in filas} == {
        ("105", "2026-03-28", SIN_DATO), ("3009", "2026-12-07", SIN_DATO)}


def test_el_jsonl_lleva_precio_desde_al_lado_de_disponible():
    """«cadena» y «sucursal_id» siguen primero (scrapeo_liviano y el catálogo leen el principio de la línea)."""
    assert st.COLUMNAS[:2] == ["cadena", "sucursal_id"]
    assert st.COLUMNAS[st.COLUMNAS.index("disponible_detalle") + 1] == "precio_desde"


# ── La historia: LOi, Sodimac y Super en Casa ─────────────────────────────────

def test_la_historia_dice_desde_cuando_no_cambia():
    h = hp.Historia("LOi", LUNES_1)
    assert h.ver(None, "1", 100, "UYU") == "<2027-01-04"    # la primera vez: «antes del» (no sabemos desde cuándo)
    assert h.ver(None, "2", 50, "USD") == "<2027-01-04"
    h = hp.Historia.de_bytes(h.a_bytes(), "LOi", LUNES_2)
    assert h.ver(None, "1", 100.0, "UYU") == "<2027-01-04"   # el mismo precio: lo que ya decía
    assert h.ver(None, "2", 55, "USD") == "2027-01-11"       # cambió: esa semana, exacto
    assert h.ver(None, "3", 10, None) == "<2027-01-11"       # nuevo: lo vimos hoy, no sabemos desde cuándo
    assert (h.vistos, h.cambiaron, h.nuevos) == (3, 1, 1)
    h = hp.Historia.de_bytes(h.a_bytes(), "LOi", LUNES_3)
    assert h.ver(None, "2", 55, "USD") == "2027-01-11"       # sigue igual desde que cambió
    assert h.ver(None, "1", 100, "USD") == "2027-01-18"      # otra moneda es otro precio
    assert h.inicio == 20270104 and h.resumen()["desde"] == "2027-01-04"


def test_cada_sucursal_tiene_su_historia():
    h = hp.Historia("SuperEnCasa", LUNES_1)
    h.ver("2049-1", "A", 389, "UYU")
    h.ver("6504-4", "A", 399, "UYU")
    h = hp.Historia.de_bytes(h.a_bytes(), "SuperEnCasa", LUNES_2)
    assert h.ver("2049-1", "A", 389, "UYU") == "<2027-01-04"
    assert h.ver("6504-4", "A", 389, "UYU") == "2027-01-11"


def test_sin_codigo_o_sin_precio_no_hay_fecha():
    h = hp.Historia("LOi", LUNES_1)
    assert h.ver(None, None, 10, "UYU") is None
    assert h.ver(None, "1", None, "UYU") is None
    assert h.ver(None, "1", "no", "UYU") is None
    assert h.filas == {}


def test_lo_que_no_se_ve_en_un_anio_se_olvida():
    h = hp.Historia("Sodimac", LUNES_1)
    h.ver(None, "viejo", 10, "UYU")
    h = hp.Historia.de_bytes(h.a_bytes(), "Sodimac", date(2028, 3, 1))
    h.ver(None, "nuevo", 20, "UYU")
    guardada = json.loads(gzip.decompress(h.a_bytes()))
    assert list(guardada["filas"][""]) == ["nuevo"]
    assert guardada["inicio"] == 20270104 and guardada["ultima"] == 20280301


def test_una_historia_de_otra_cadena_o_rota_no_se_usa():
    with pytest.raises(ValueError):
        hp.Historia.de_bytes(hp.Historia("LOi", LUNES_1).a_bytes(), "Sodimac")
    with pytest.raises(ValueError):
        hp.Historia.de_bytes(b"no es gzip", "LOi")


def test_es_chica():
    """Super en Casa: ~218.000 filas (59 locales). Comprimida, unos pocos MB."""
    h = hp.Historia("SuperEnCasa", LUNES_1)
    for local in range(59):
        for k in range(3700):
            h.ver(f"{2000 + local}-1", f"{k:015d}", 100 + k % 400, "UYU")
    assert len(h.a_bytes()) < 3_000_000


@pytest.mark.parametrize("valores, esperado", [
    (["2026-03-28", "2026-12-07", "2026-11-09"], "2026-12-07"),   # cambió en alguna sucursal el 07/12
    (["<2027-01-04", "2026-12-07"], "<2027-01-04"),               # una no cambió desde antes del 04/01
    (["<2026-12-07", "2026-12-07"], "2026-12-07"),                # empatan: el exacto
    ([None, "", "x", "2026-03-28"], "2026-03-28"),
    ([None], None),
])
def test_de_varias_sucursales_vale_la_mas_nueva(valores, esperado):
    assert hp.el_mas_nuevo(valores) == esperado


def test_la_celda_del_excel():
    assert hp.texto_excel("2026-03-28") == date(2026, 3, 28)
    assert hp.texto_excel("<2027-01-04") == "antes del 04/01/2027"
    assert hp.texto_excel(None) is None and hp.texto_excel("x") is None


# ── Dónde se guarda: el Drive (almacén, archivos fijos) o una carpeta ─────────

def test_en_el_drive_es_un_archivo_fijo_que_el_barrido_de_huerfanos_no_ve():
    drive = almacen.EnMemoria()
    alm = almacen.Almacen(drive)
    lugar = hp.EnDrive(alm)
    h = hp.abrir("LOi", hoy=LUNES_1, lugar=lugar)
    h.ver(None, "1", 100, "UYU")
    assert hp.guardar(h)
    [archivo] = drive.archivos.values()
    assert archivo["clave"] == "Precios/Historia/LOi.json.gz" and archivo["origen"] == almacen.ORIGEN_FIJO
    assert drive.todos() == []   # el barrido (scripts/archivos_al_drive.py --huerfanos) lista solo «core-tienda»
    h = hp.abrir("LOi", hoy=LUNES_2, lugar=lugar)
    assert h.ver(None, "1", 120, "UYU") == "2027-01-11"
    assert hp.guardar(h)
    [archivo] = drive.archivos.values()   # reemplazado: el de antes se borró después de subir el nuevo
    assert json.loads(gzip.decompress(archivo["datos"]))["ultima"] == 20270111


def test_si_quedaron_dos_se_lee_el_mas_nuevo_y_el_proximo_reemplazo_los_borra():
    drive = almacen.EnMemoria()
    alm = almacen.Almacen(drive)
    clave = hp.clave("Sodimac")
    drive.subir(clave, b"viejo", "application/gzip", origen=almacen.ORIGEN_FIJO)
    drive.subir(clave, b"nuevo", "application/gzip", origen=almacen.ORIGEN_FIJO)
    assert alm.leer_fijo(clave) == b"nuevo"
    alm.reemplazar_fijo(clave, b"otro", "application/gzip")
    assert [f["datos"] for f in drive.archivos.values()] == [b"otro"]
    assert alm.leer_fijo("Precios/Historia/Nada.json.gz") is None


def test_si_el_drive_no_contesta_la_corrida_sigue_sin_fecha_y_no_pisa_la_historia():
    drive = almacen.EnMemoria()
    lugar = hp.EnDrive(almacen.Almacen(drive))
    h = hp.abrir("LOi", hoy=LUNES_1, lugar=lugar)
    h.ver(None, "1", 100, "UYU")
    hp.guardar(h)
    drive.falla = ConnectionError("sin red")
    assert hp.abrir("LOi", hoy=LUNES_2, lugar=lugar) is None
    assert len(drive.archivos) == 1 and drive.pedidos.count("subir") == 1


def test_una_historia_ilegible_no_se_pisa():
    drive = almacen.EnMemoria()
    drive.subir(hp.clave("LOi"), b"basura", "application/gzip", origen=almacen.ORIGEN_FIJO)
    assert hp.abrir("LOi", hoy=LUNES_1, lugar=hp.EnDrive(almacen.Almacen(drive))) is None


def test_solo_las_tres_cadenas_sin_stock_ni_fecha_llevan_historia(tmp_path):
    assert set(hp.CON_HISTORIA) == {"LOi", "Sodimac", "SuperEnCasa"}
    for cadena in ("GDU", "Ta-Ta", "ElDorado", "FarmaShop", "Electrohogar"):
        assert hp.abrir(cadena, str(tmp_path)) is None
    assert hp.abrir("LOi", "no") is None


def test_auto_es_el_drive_solo_con_el_permiso_en_el_entorno(monkeypatch, tmp_path):
    """«auto» (lo de siempre, el servidor) mira las variables de entorno, nunca el archivo de autorizar_drive.py: una
    prueba en una PC autorizada no escribe en el Drive del Escuadrón."""
    for var in ("DRIVE_ESCUADRON_REFRESH_TOKEN", "DRIVE_ESCUADRON_CLIENT_ID", "DRIVE_ESCUADRON_CLIENT_SECRET"):
        monkeypatch.delenv(var, raising=False)
    almacen.olvidar()
    assert hp.donde("auto") is None
    monkeypatch.setenv("DRIVE_ESCUADRON_REFRESH_TOKEN", "prueba")
    monkeypatch.setenv("DRIVE_ESCUADRON_CLIENT_ID", "prueba")
    monkeypatch.setenv("DRIVE_ESCUADRON_CLIENT_SECRET", "prueba")
    almacen.olvidar()
    assert isinstance(hp.donde("auto"), hp.EnDrive)   # sin conectarse todavía: lo hace al leer
    almacen.olvidar()
    assert hp.donde("no") is None
    assert isinstance(hp.donde(str(tmp_path)), hp.EnCarpeta)


# ── El scrapeo: cada fila con su fecha y la historia al día al terminar ───────

def _loi(precios: dict):
    def bajar(salida):
        for sku, precio in precios.items():
            salida.fila(cadena="LOi", sku=sku, nombre=f"P {sku}", precio=precio, moneda="UYU", disponible=SI)
        salida.medir(len(precios), len(precios), len(precios), "productos", "prueba")
    return bajar


def _filas(carpeta: Path, nombre: str) -> dict:
    return {f["sku"]: f["precio_desde"] for f in
            (json.loads(x) for x in (carpeta / nombre).read_text(encoding="utf-8").splitlines())}


def test_loi_semana_a_semana(tmp_path, monkeypatch):
    historia = tmp_path / "historia"
    datos = tmp_path / "datos"

    def correr(dia, precios, *extra):
        monkeypatch.setattr(hp, "hoy_uy", lambda: dia)
        monkeypatch.setattr(st, "cadenas_disponibles", lambda cache, limite, *_: {"LOi": _loi(precios)})
        return st.main(["--dir", str(datos), "--cadenas", "LOi", "--sin-excel", "--historia", str(historia), *extra])

    assert correr(LUNES_1, {"1": 100, "2": 200}) == 0
    assert _filas(datos, "LOi.jsonl") == {"1": "<2027-01-04", "2": "<2027-01-04"}
    resumen = json.loads((datos / "resumen.json").read_text(encoding="utf-8"))["LOi"]["historia_precios"]
    assert resumen["desde"] == "2027-01-04" and resumen["guardada"] is True and resumen["nuevos"] == 2
    # Con tope de páginas (una prueba): se lee y NO se guarda.
    assert correr(LUNES_2, {"1": 999}, "--limite-paginas", "1") == 0
    assert _filas(datos, "LOi.jsonl") == {"1": "2027-01-11"}
    assert correr(LUNES_2, {"1": 100, "2": 210, "3": 5}) == 0
    assert _filas(datos, "LOi.jsonl") == {"1": "<2027-01-04", "2": "2027-01-11", "3": "<2027-01-11"}


def test_una_corrida_que_se_corta_no_toca_la_historia(tmp_path, monkeypatch):
    historia = tmp_path / "historia"

    def rota(salida):
        salida.fila(cadena="Sodimac", sku="1", precio=10.0)
        raise RuntimeError("el sitio cambió algo")

    monkeypatch.setattr(st, "cadenas_disponibles", lambda cache, limite, *_: {"Sodimac": rota})
    assert st.main(["--dir", str(tmp_path / "d"), "--cadenas", "Sodimac", "--sin-excel", "--historia",
                    str(historia)]) == 1
    assert not (historia / "Sodimac.json.gz").exists()


def test_las_cadenas_con_stock_no_llevan_fecha(tmp_path, monkeypatch):
    def tata(salida):
        salida.fila(cadena="Ta-Ta", sucursal_id="1", sku="1", precio=10.0, disponible=SI)
        salida.medir(1, 1, 1, "productos", "prueba")

    monkeypatch.setattr(st, "cadenas_disponibles", lambda cache, limite, *_: {"Ta-Ta": tata})
    assert st.main(["--dir", str(tmp_path), "--cadenas", "Ta-Ta", "--sin-excel", "--historia",
                    str(tmp_path / "h")]) == 0
    assert _filas(tmp_path, "Ta-Ta.jsonl") == {"1": None}
    assert not (tmp_path / "h").exists()
    assert "historia_precios" not in json.loads((tmp_path / "resumen.json").read_text(encoding="utf-8"))["Ta-Ta"]


# ── Los Excel ─────────────────────────────────────────────────────────────────

def _fila(cadena, suc, sku, desde=None, disponible=None, precio=100):
    return {"cadena": cadena, "sucursal_id": suc, "sucursal": suc, "sku": sku, "barcode": None, "nombre": f"P {sku}",
            "marca": None, "categoria": None, "precio": precio, "precio_lista": None, "moneda": "UYU",
            "disponible": disponible or SIN_DATO, "precio_desde": desde, "url": f"https://x/{sku}"}


def _jsonl(ruta: Path, filas: list[dict]) -> None:
    ruta.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas), encoding="utf-8")


def test_el_excel_por_sucursal_lleva_la_fecha_al_lado_de_disponible(tmp_path):
    _jsonl(tmp_path / "GDU.jsonl", [_fila("Disco", "Disco Centro", "1", "2026-03-28"),
                                    _fila("Disco", "Disco Centro", "2", "2026-12-07"),
                                    _fila("Disco", "Disco Pocitos", "1")])          # un JSONL de antes: vacía
    _jsonl(tmp_path / "LOi.jsonl", [_fila("LOi", None, "7", "<2027-01-04", SI), _fila("LOi", None, "8", "2027-01-11", SI)])
    _jsonl(tmp_path / "ElDorado.jsonl", [_fila("ElDorado", "Florida", "1", None, SI)])
    indice = sps.armar(tmp_path, tmp_path / "excel", fecha="2027-01-11")
    archivos = {a["cadena"]: tmp_path / "excel" / a["archivo"] for a in indice["archivos"]}

    wb = load_workbook(archivos["Disco"])
    hoja = wb["Precios"]
    encabezado = [c.value for c in hoja[1]]
    assert encabezado[9:12] == ["Disponible", "Precio sin cambios desde", "Link"]
    assert hoja.auto_filter.ref == "A1:L4"
    celdas = {(r[0].value, r[1].value): r[10] for r in hoja.iter_rows(min_row=2)}
    assert celdas[("Disco Centro", "1")].value == datetime(2026, 3, 28)    # una fecha de verdad (se filtra y ordena)
    assert celdas[("Disco Centro", "1")].number_format == "dd/mm/yyyy"
    assert celdas[("Disco Centro", "2")].value == datetime(2026, 12, 7)
    assert celdas[("Disco Pocitos", "1")].value is None
    notas = [c.value for c in wb["Sucursales"]["A"] if c.value]
    assert sps.NOTA_DISPONIBLE in notas and sps.NOTA_PRECIO_DESDE in notas
    assert notas.index(sps.NOTA_DISPONIBLE) < notas.index(sps.NOTA_PRECIO_DESDE)   # «Disponible» primero
    assert any(n.startswith("Disco: la fecha la da GDU") for n in notas)

    wb = load_workbook(archivos["LOi"])
    valores = {r[1]: r[10] for r in wb["Precios"].iter_rows(min_row=2, values_only=True)}
    assert valores == {"7": "antes del 04/01/2027", "8": datetime(2027, 1, 11)}
    notas = [c.value for c in wb["Sucursales"]["A"] if c.value]
    assert any(n.startswith("LOi: lista solo lo habilitado") and "la fecha sale de nuestros scrapeos" in n and n.endswith(
        "La historia de LOi arranca el 04/01/2027.") for n in notas)

    wb = load_workbook(archivos["El Dorado"])   # publica el stock: vacía, y su hoja no habla de otra fuente
    assert [r[10] for r in wb["Precios"].iter_rows(min_row=2, values_only=True)] == [None]
    assert not any(str(n).startswith("El Dorado: la fecha") for n in (c.value for c in wb["Sucursales"]["A"]))


def test_el_liviano_lleva_la_fecha_mas_nueva_de_sus_sucursales(tmp_path):
    _jsonl(tmp_path / "GDU.jsonl", [_fila("Disco", "Disco Centro", "1", "2026-03-28"),
                                    _fila("Disco", "Disco Pocitos", "1", "2026-12-07", precio=110),
                                    _fila("Disco", "Disco Centro", "2", "2026-03-27")])
    _jsonl(tmp_path / "ElDorado.jsonl", [_fila("ElDorado", "Florida", "1", None, SI)])
    _jsonl(tmp_path / "LOi.jsonl", [_fila("LOi", None, "7", "<2027-01-04", SI)])
    sl.armar(tmp_path, tmp_path / "liviano.xlsx", recorte=None)
    wb = load_workbook(tmp_path / "liviano.xlsx")
    hoja = wb["Productos"]
    encabezado = [c.value for c in hoja[1]]
    assert encabezado[12:16] == ["Disponible en", "Sin stock en", "Precio sin cambios desde", "Link"]
    filas = {(r[0].value, r[1].value): r[14] for r in hoja.iter_rows(min_row=2)}
    assert filas[("Disco", "1")].value == datetime(2026, 12, 7) and filas[("Disco", "1")].number_format == "DD/MM/YYYY"
    assert filas[("Disco", "2")].value == datetime(2026, 3, 27)
    assert filas[("ElDorado", "1")].value is None
    assert filas[("LOi", "7")].value == "antes del 04/01/2027"
    assert sl.NOTA_PRECIO_DESDE in [r[0] for r in wb["Resumen"].iter_rows(values_only=True) if r]
