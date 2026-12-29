"""Los precios de la semana en poca memoria (08/12/2026, para el servidor de la plataforma: 512 MB
compartidos con la API). El liviano, los Excel por sucursal y el veredicto ya no tienen todo en
memoria, y los JSONL pueden venir comprimidos. Estas pruebas cuidan que salga EXACTAMENTE lo mismo
que con la forma de antes (escrita acá como referencia), con filas que empatan, repetidas, sin
nombre, en mayúsculas y minúsculas, y con GDU (tres cadenas en un archivo)."""
import gzip
import json
import random
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import jsonl_scrapeo  # noqa: E402
import scrapeo_excel as se  # noqa: E402
import scrapeo_liviano as sl  # noqa: E402
import scrapeo_por_sucursal as ps  # noqa: E402
import veredicto_scrapeo as vs  # noqa: E402


def _filas_al_azar(semilla: int, n: int = 600) -> list[dict]:
    """Como las de scrapeo_total: Disco, Devoto y Géant en GDU, con repetidas y empates a propósito."""
    r = random.Random(semilla)
    nombres = ["Arroz 5 kg", "arroz 5 KG", "Aceite", None, "", "Yerba 1 kg", "Ñandú", "ÁGUILA", "aguila"]
    filas = []
    for _ in range(n):
        cadena = r.choice(["Disco", "Devoto", "Geant"])
        suc = r.choice([f"{cadena} Centro", f"{cadena} Pocitos", f"{cadena} Carrasco", None])
        sku = r.choice(["1", "2", "3", "10", "", None, 7])
        filas.append({"cadena": cadena, "sucursal_id": suc, "sucursal": suc, "sku": sku, "barcode": r.choice(["77", None]),
                      "nombre": r.choice(nombres), "marca": "M", "categoria": "C",
                      "precio": r.choice([100, 100.0, 99.5, 120, None, ""]), "precio_lista": r.choice([None, 130]),
                      "moneda": r.choice(["UYU", "USD", None]), "url": f"https://x/{sku}?sc=1",
                      "bajado": "2026-12-14T04:00:00"})
    return filas


def _escribir(ruta: Path, filas: list[dict], comprimido: bool = False) -> Path:
    texto = "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas)
    if comprimido:
        ruta = ruta.with_name(ruta.name + ".gz")
        with gzip.open(ruta, "wt", encoding="utf-8") as f:
            f.write(texto)
    else:
        ruta.write_text(texto, encoding="utf-8")
    return ruta


# ── Los Excel por sucursal ────────────────────────────────────────────────────

def _referencia_por_sucursal(filas: list[dict], valor: str) -> list[tuple]:
    """La forma de antes: todas las filas de la parte en memoria y un sort."""
    vistos, por_suc = {}, {}
    for reg in filas:
        if reg.get("cadena") != valor or reg.get("precio") in (None, ""):
            continue
        suc = reg.get("sucursal") or ps.SIN_SUCURSAL
        sku = str(reg.get("sku") or "")
        vistos.setdefault(suc, set())
        if sku and sku in vistos[suc]:
            continue
        vistos[suc].add(sku)
        por_suc.setdefault(suc, []).append(ps._fila(reg))
    todas = [f for suc in sorted(por_suc, key=lambda s: ps._slug(s).lower()) for f in por_suc[suc]]
    todas.sort(key=lambda r: ((r[3] or "").casefold(), str(r[1] or ""), r[0] or ""))
    return [(f[0], str(f[1]) if f[1] not in (None, "") else None, f[3] or None, float(f[7])) for f in todas]


@pytest.mark.parametrize("semilla", [1, 2, 3])
@pytest.mark.parametrize("comprimido", [False, True])
def test_por_sucursal_sale_igual_que_ordenando_todo_en_memoria(tmp_path, semilla, comprimido):
    filas = _filas_al_azar(semilla)
    _escribir(tmp_path / "GDU.jsonl", filas, comprimido)
    indice = ps.armar(tmp_path, tmp_path / "excel", fecha="2026-12-14")
    for nombre, valor in (("Disco", "Disco"), ("Devoto", "Devoto"), ("Géant", "Geant")):
        [archivo] = [a for a in indice["archivos"] if a["cadena"] == nombre]
        ws = load_workbook(tmp_path / "excel" / archivo["archivo"], read_only=True)["Precios"]
        hechas = [(f[0], f[1], f[3], f[7]) for f in ws.iter_rows(min_row=2, values_only=True)]
        assert hechas == _referencia_por_sucursal(filas, valor), nombre
        assert archivo["filas"] == len(hechas) == sum(archivo["productos"].values())
    assert not list((tmp_path / "excel").glob("por_sucursal_*"))  # lo temporal se borró


# ── El liviano ────────────────────────────────────────────────────────────────

def _referencia_liviano(carpeta: Path, presentes: set) -> tuple[list, dict]:
    """La forma de antes: los productos de todas las cadenas juntos en memoria."""
    productos = sl.agrupar(reg for ruta in sorted(carpeta.glob("*.jsonl")) for reg in se._leer(ruta))
    resumen = sl.resumen_de(productos, {}, presentes)
    orden = {c["cadena"]: i for i, c in enumerate(resumen["cadenas"])}
    filas = [[se._limpiar(v) for v in sl.fila(p)]
             for p in sorted(productos.values(), key=lambda p: (orden.get(p["cadena"], 99), (p["nombre"] or "").casefold()))]
    return filas, resumen


@pytest.mark.parametrize("semilla", [1, 2, 3])
def test_el_liviano_sale_igual_que_con_todo_en_memoria(tmp_path, semilla):
    referencia = tmp_path / "referencia"
    referencia.mkdir()
    gdu = _filas_al_azar(semilla)
    gdu.insert(5, "{\"cadena\": \"Disco\", \"sku\": ")  # la última línea a medio escribir de un corte
    otras = [{**f, "cadena": "Pigalle", "sucursal": None} for f in _filas_al_azar(semilla + 10, 80)]
    for carpeta, comprimido in ((referencia, False), (tmp_path, True)):
        for nombre, filas in (("GDU", gdu), ("Pigalle", otras)):
            texto = "".join((f if isinstance(f, str) else json.dumps(f, ensure_ascii=False)) + "\n" for f in filas)
            if comprimido:
                with gzip.open(carpeta / f"{nombre}.jsonl.gz", "wt", encoding="utf-8") as fh:
                    fh.write(texto)
            else:
                (carpeta / f"{nombre}.jsonl").write_text(texto, encoding="utf-8")
    esperadas, resumen_esperado = _referencia_liviano(referencia, {"GDU", "Pigalle"})

    resumen = sl.armar(tmp_path, tmp_path / "liviano.xlsx", recorte=None)  # todo (el adjunto, abajo)
    hechas = [list(f) for f in load_workbook(tmp_path / "liviano.xlsx", read_only=True)["Productos"].iter_rows(
        min_row=2, values_only=True)]
    hechas = [[float(v) if isinstance(v, (int, float)) else v for v in f] for f in hechas]
    # Leído del Excel, un texto vacío vuelve como nada y 100.0 como 100.
    assert hechas == [[None if v == "" else float(v) if isinstance(v, (int, float)) else v for v in f] for f in esperadas]
    assert resumen["cadenas"] == resumen_esperado["cadenas"]
    assert resumen["total_productos"] == resumen_esperado["total_productos"] == len(esperadas)
    assert "GDU" not in resumen["fallaron"] and "Pigalle" not in resumen["fallaron"]
    assert not list(tmp_path.glob("liviano_*"))  # lo temporal se borró


@pytest.mark.parametrize("semilla", [4, 5])
def test_el_adjunto_sale_igual_que_si_solo_se_hubiera_bajado_lo_de_pricing(tmp_path, semilla):
    """Desde el 29/12/2026 el lunes baja el total y el adjunto saltea al leer lo que no es de pricing (sin
    armar el JSON de esas filas): sale lo mismo que el liviano de antes, que tenía solo esas filas."""
    r = random.Random(semilla)
    ids = ["105", "3009", "1501", "101", "3500", None]   # tres del adjunto y tres que no
    gdu = [{**f, "sucursal_id": i, "sucursal": f"{f['cadena']} {i}"}
           for f, i in ((f, r.choice(ids)) for f in _filas_al_azar(semilla))]
    pigalle = [{**f, "cadena": "Pigalle", "sucursal": None, "sucursal_id": None} for f in _filas_al_azar(semilla + 10, 50)]
    solo = tmp_path / "solo"
    solo.mkdir()
    _escribir(solo / "GDU.jsonl", [f for f in gdu if f["sucursal_id"] in vs.SUCURSALES_GDU_DEL_ADJUNTO])
    total = tmp_path / "total"
    total.mkdir()
    _escribir(total / "GDU.jsonl", gdu, comprimido=True)
    _escribir(total / "Pigalle.jsonl", pigalle)

    esperado = sl.armar(solo, solo / "x.xlsx", recorte=None)
    hecho = sl.armar(total, total / "x.xlsx")

    def filas(carpeta):
        return [list(f) for f in load_workbook(carpeta / "x.xlsx", read_only=True)["Productos"].iter_rows(
            min_row=2, values_only=True)]
    assert filas(total) == filas(solo) and filas(total)
    assert hecho["cadenas"] == esperado["cadenas"] and hecho["total_productos"] == esperado["total_productos"]
    assert hecho["sucursales"] == esperado["sucursales"] and hecho["solo_pricing"] is True


def test_la_cadena_de_una_linea_sin_leerla_entera():
    assert sl._cadena_de('{"cadena": "Ta-Ta", "sku": "1"}') == "Ta-Ta"
    assert sl._cadena_de('{"cadena": "Dis\\"co", "sku": "1"}') == 'Dis"co'
    assert sl._cadena_de('{"cadena": null, "sku": "1"}') is None
    assert sl._cadena_de('{"sku": "1", "cadena": "LOi"}') == "LOi"  # otro orden: la lee entera
    assert sl._cadena_de("no es json") is sl._ROTA


# ── El veredicto ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("comprimido", [False, True])
def test_el_veredicto_cuenta_las_repetidas_igual_que_con_un_set(tmp_path, comprimido):
    filas = _filas_al_azar(4, 3000)
    ruta = _escribir(tmp_path / "GDU.jsonl", filas, comprimido)
    vistas, repetidas = set(), 0
    for f in filas:
        clave = (f.get("sucursal") or "", str(f.get("sku")))
        repetidas += clave in vistas
        vistas.add(clave)
    calidad = vs.calcular_calidad(ruta)
    assert calidad["filas"] == len(filas) and calidad["repetidos"] == repetidas > 0
    assert any("repetidas" in c for c in calidad["cortes"])
    assert jsonl_scrapeo.ruta_de(tmp_path, "GDU") == ruta


# ── Los JSONL comprimidos ─────────────────────────────────────────────────────

def test_scrapeo_total_los_deja_comprimidos_si_se_lo_piden(tmp_path, monkeypatch):
    import scrapeo_total as st  # noqa: PLC0415  (importa la app)

    (tmp_path / "Ta-Ta.jsonl").write_text('{"cadena": "Ta-Ta"}\n', encoding="utf-8")  # el de otra corrida
    monkeypatch.setenv("SCRAPEO_JSONL_GZ", "1")
    s = st.Salida(tmp_path, "Ta-Ta")
    s.fila(cadena="Ta-Ta", sku="1", precio=10)
    s.cerrar()
    assert s.ruta.name == "Ta-Ta.jsonl.gz" and not (tmp_path / "Ta-Ta.jsonl").exists()
    with jsonl_scrapeo.abrir(s.ruta) as f:
        assert json.loads(f.readline())["sku"] == "1"
    monkeypatch.setenv("SCRAPEO_JSONL_GZ", "0")
    s = st.Salida(tmp_path, "Ta-Ta")
    s.fila(cadena="Ta-Ta", sku="2", precio=10)
    s.cerrar()
    assert s.ruta.name == "Ta-Ta.jsonl" and not (tmp_path / "Ta-Ta.jsonl.gz").exists()


def test_todos_uno_por_cadena_y_el_comprimido_gana(tmp_path):
    for nombre in ("Pigalle.jsonl", "GDU.jsonl", "GDU.jsonl.gz", "LOi.jsonl.gz", "GDU.jsonl.gz.tmp"):
        (tmp_path / nombre).write_text("", encoding="utf-8")
    assert [r.name for r in jsonl_scrapeo.todos(tmp_path)] == ["GDU.jsonl.gz", "LOi.jsonl.gz", "Pigalle.jsonl"]
    assert jsonl_scrapeo.nombre_de(tmp_path / "GDU.jsonl.gz") == "GDU"
    assert jsonl_scrapeo.ruta_de(tmp_path, "Pigalle").name == "Pigalle.jsonl"
    assert jsonl_scrapeo.ruta_de(tmp_path, "Mosca").name == "Mosca.jsonl"  # no está: el de siempre


# ── Poco procesador: una conexión por hilo ────────────────────────────────────

def test_scrapeo_total_reusa_la_conexion_de_cada_hilo_sin_guardar_cookies(monkeypatch):
    """Sin sesión, cada requests.get/post armaba su conexión y cargaba todos los certificados (~1 s de
    procesador por pedido en una PC; Pigalle sola, ~225 s). Ahora cada hilo reusa la suya, sin cookies:
    cada pedido va como antes, por la misma conexión. Y al terminar, requests queda como estaba."""
    import threading
    from http.cookiejar import Cookie

    import requests
    import scrapeo_total as st  # noqa: PLC0415  (importa la app)

    sesiones = []

    def request(self, method, url, **kw):
        sesiones.append(self)
        return (method, url, kw.get("params"))
    monkeypatch.setattr(requests.Session, "request", request)
    original = requests.api.request
    with st.conexiones_reusadas():
        assert requests.get("https://x.prueba/a", params={"p": 1}) == ("get", "https://x.prueba/a", {"p": 1})
        requests.post("https://x.prueba/graphql", json={})
        hilo = threading.Thread(target=lambda: requests.get("https://x.prueba/b"))
        hilo.start()
        hilo.join()
        assert sesiones[0] is sesiones[1] and sesiones[2] is not sesiones[0]  # una por hilo
        galleta = Cookie(0, "s", "1", None, False, "x.prueba", True, False, "/", True, False, None, False, None, None, {})
        assert not sesiones[0].cookies._policy.set_ok(galleta, None)  # no guarda cookies
        assert isinstance(sesiones[0].get_adapter("https://x.prueba"), st.AdaptadorTLS)
        assert isinstance(st.tata._SESSION.get_adapter("https://www.tata.com.uy"), st.AdaptadorTLS)
    assert requests.api.request is original
    assert not isinstance(st.tata._SESSION.get_adapter("https://www.tata.com.uy"), st.AdaptadorTLS)  # como estaba


def test_los_certificados_se_cargan_una_vez_y_se_verifica_igual():
    """Requests cargaba los certificados (certifi) en cada conexión nueva: ~0,4 s de procesador en una PC.
    San Roque, El Clon y Divino cierran la conexión en cada página. Con AdaptadorTLS todas usan un contexto
    con los certificados ya cargados, que verifica igual: el certificado y el nombre del sitio."""
    import ssl

    import scrapeo_total as st  # noqa: PLC0415  (importa la app)

    contexto = st.contexto_tls()
    assert contexto is st.contexto_tls()  # uno solo
    assert contexto.verify_mode == ssl.CERT_REQUIRED and contexto.check_hostname
    assert contexto.cert_store_stats()["x509_ca"] > 50  # los de certifi, ya cargados
    adaptador = st.AdaptadorTLS()
    pool = adaptador.poolmanager.connection_from_url("https://www.sanroque.com.uy/catalogo")
    assert pool.conn_kw["ssl_context"] is contexto
    adaptador.cert_verify(pool, "https://www.sanroque.com.uy/catalogo", True, None)
    assert pool.ca_certs is None and pool.cert_reqs == "CERT_REQUIRED"  # no se vuelven a cargar
    # Por un proxy (la nube), el pool no lleva el contexto compartido: va como siempre, con sus certificados.
    proxy = adaptador.proxy_manager_for("http://proxy.prueba:3128").connection_from_url("https://www.sanroque.com.uy/")
    adaptador.cert_verify(proxy, "https://www.sanroque.com.uy/", True, None)
    assert proxy.ca_certs and "ssl_context" not in proxy.conn_kw
    # Un pedido que no verifica (ninguno del scrapeo) no pasa por el contexto compartido.
    enviados = []
    adaptador._comun.send = lambda request, **kw: enviados.append(kw["verify"])
    adaptador.send(object(), verify=False)
    assert enviados == [False] and contexto.verify_mode == ssl.CERT_REQUIRED
