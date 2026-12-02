"""El veredicto del scrapeo de los lunes (scripts/veredicto_scrapeo.py).

Ivan (02/12/2026) quiere que el equipo técnico arregle el scrapeo cuando falla y
que le mande el arreglo «si funciona y tienen éxito en la prueba, en ese caso y
solo en ese caso». El que dice si una cadena salió completa es este script, con
los números de la corrida: acá, carpetas armadas a mano (cadenas.tsv,
resumen.json, corrida.log y un JSONL chico), sin red.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import veredicto_scrapeo as vs  # noqa: E402

FIN = ["=== Excel liviano 05:00:00", "=== Excel por sucursal 05:01:00",
       "=== Sin subida: no hay clave del Storage", "=== Listo 05:02:00"]


def _sucursal(publica, vistos, con_precio=None, filas=None, fallidos=()):
    con_precio = vistos if con_precio is None else con_precio
    return {"publica": publica, "vistos": vistos, "con_precio": con_precio,
            "filas": con_precio if filas is None else filas, "fallidos": list(fallidos)}


def _entrada(publica, vistos, con_precio=None, filas=None, sucursales=None, fallidos=(), fin=None, extra=None,
             esperadas=None, estado="terminó", error=None, limitada=False):
    con_precio = vistos if con_precio is None else con_precio
    cob = {"unidad": "productos", "referencia": "lo que dice el sitio", "publica": publica, "vistos": vistos,
           "con_precio": con_precio}
    if esperadas is not None:
        cob["sucursales_esperadas"] = esperadas
    sucursales = sucursales or {}
    if filas is None:
        filas = sum(s["filas"] for s in sucursales.values()) if sucursales else con_precio
    return {"filas": filas, "total_reportado": publica, "bajado": "2026-12-07T05:00:00", "estado": estado,
            "error": error, "segundos": 60, "limitada": limitada, "cobertura": cob, "sucursales": sucursales,
            "fallidos": list(fallidos)[:50], "fallidos_total": len(fallidos), "fin": fin, "extra": extra or {}}


def _corrida(tmp_path: Path, cadenas: dict, antes=(), despues=FIN, pip=None, jsonl=None) -> Path:
    """cadenas: {nombre: (rc, entrada o None, líneas de su tramo)}; rc None = no corrió."""
    carpeta = tmp_path / "corrida"
    carpeta.mkdir(exist_ok=True)
    tsv, log, resumen = [], list(antes), {}
    for i, (cadena, (rc, entrada, tramo)) in enumerate(cadenas.items()):
        if rc is not None:
            tsv.append(f"{cadena}\t{rc}\t{1000 + 100 * i}\t{1060 + 100 * i}")
            log.append(f"=== {cadena} 04:0{i}:00 (tope 30m)")
            log.extend(tramo)
            if rc == 124:
                log.append(f"!!! {cadena} pasó su tope (30m)")
            elif rc:
                log.append(f"!!! {cadena} terminó con error (código {rc})")
        if entrada is not None:
            resumen[cadena] = entrada
    log.extend(despues)
    (carpeta / "cadenas.tsv").write_text("\n".join(tsv) + "\n", encoding="utf-8")
    (carpeta / "corrida.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    if resumen:
        (carpeta / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False), encoding="utf-8")
    if pip is not None:
        (carpeta / "pip.log").write_text("\n".join(pip) + "\n", encoding="utf-8")
    for cadena, filas in (jsonl or {}).items():
        (carpeta / f"{cadena}.jsonl").write_text("\n".join(json.dumps(f, ensure_ascii=False) for f in filas) + "\n",
                                                 encoding="utf-8")
    return carpeta


def _juzgar(carpeta: Path, cadena: str, **kw) -> dict:
    return vs.juzgar(cadena, vs.Corrida(carpeta), **kw)


def _tata(sucursales: dict, fallidos=()) -> dict:
    vistos = max(s["vistos"] for s in sucursales.values())
    return _entrada(max(s["publica"] or 0 for s in sucursales.values()) or None, vistos, sucursales=sucursales,
                    fallidos=fallidos, esperadas=list(sucursales))


# ── Completa o no ────────────────────────────────────────────────────────

def test_completa_si_cada_sucursal_pasa_el_99(tmp_path):
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, _tata({"Salto": _sucursal(8945, 8940, 8878),
                                                      "Rocha": _sucursal(7465, 7465, 7300)}), [])})
    r = _juzgar(carpeta, "Ta-Ta")
    assert r["resultado"] == vs.COMPLETA, r["motivos"]
    assert r["linea"] == "2 sucursales; la más baja, Salto, 99,9 % (8.940 de 8.945)"


def test_una_sucursal_debajo_del_99_la_nombra_con_sus_numeros(tmp_path):
    carpeta = _corrida(tmp_path, {"ElDorado": (0, _tata({"Montevideo": _sucursal(9987, 9987),
                                                         "Rocha": _sucursal(9812, 0, 0)}), [])})
    r = _juzgar(carpeta, "ElDorado")
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR
    assert r["linea"] == "Rocha 0 de 9.812 (0 %)"


def test_pedidos_que_quedaron_fallando_no_es_completa_aunque_pase_el_99(tmp_path):
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, _tata({"Salto": _sucursal(1000, 999)},
                                                     fallidos=["categoría almacen/desayuno (Salto)"]), [])})
    r = _juzgar(carpeta, "Ta-Ta")
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR
    assert r["linea"] == "1 pedido no salió ni reintentando"
    assert "No salieron: categoría almacen/desayuno (Salto)" in r["motivos"][0]["detalle"]


def test_sin_poder_medir_lo_que_publica_no_es_completa(tmp_path):
    carpeta = _corrida(tmp_path, {
        "Ta-Ta": (0, _tata({"Salto": _sucursal(1000, 1000), "Rocha": _sucursal(None, 990)}), []),
        "LOi": (0, _entrada(None, 3000), []),
    })
    assert _juzgar(carpeta, "Ta-Ta")["linea"] == "no se pudo medir lo que publica Rocha"
    assert _juzgar(carpeta, "LOi")["linea"] == "no se pudo medir lo que publica"


def test_falta_una_sucursal_esperada(tmp_path):
    entrada = _tata({"Salto": _sucursal(1000, 1000)})
    entrada["cobertura"]["sucursales_esperadas"] = ["Salto", "Melo"]
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, entrada, [])})
    assert _juzgar(carpeta, "Ta-Ta")["linea"] == "falta Melo"


def test_paso_su_tope_y_se_corto(tmp_path):
    carpeta = _corrida(tmp_path, {
        "GDU": (124, None, ["2026-12-07 04:59:00,000 INFO GDU: página 600/671, 4.000.000 filas"]),
        "LOi": (1, _entrada(None, 0, estado="error", error="RuntimeError: el sitio cambió algo"), []),
        "Pigalle": (0, None, []),
    })
    assert _juzgar(carpeta, "GDU")["linea"] == "pasó su tope (30 min)"
    assert _juzgar(carpeta, "LOi")["linea"] == "se cortó: RuntimeError: el sitio cambió algo"
    assert _juzgar(carpeta, "Pigalle")["linea"] == "terminó sin resumen"


# ── De afuera, o ya conocido ─────────────────────────────────────────────

_PROXY = ("(Caused by ProxyError('Unable to connect to proxy', OSError('Tunnel connection failed: 403 "
          "Forbidden')))")


def test_la_red_del_entorno_no_es_del_codigo_y_dice_el_dominio(tmp_path):
    linea = ("2026-12-07 04:40:01,000 ERROR LOi: se cortó — HTTPSConnectionPool(host='90i0mrelm2-dsn.algolia.net', "
             f"port=443): Max retries exceeded with url: /1/indexes/*/queries {_PROXY}")
    carpeta = _corrida(tmp_path, {"LOi": (1, _entrada(None, 0, estado="error", error="ProxyError: …"), [linea])})
    r = _juzgar(carpeta, "LOi")
    assert r["resultado"] == vs.NO_ES_DEL_CODIGO
    assert r["externo"] == {"tipo": "red", "dominios": ["90i0mrelm2-dsn.algolia.net"]}
    assert r["linea"] == ("la red del entorno no deja pasar 90i0mrelm2-dsn.algolia.net "
                          "(hay que agregarlo en Allowed domains)")


def _no_resuelve(cadena: str, dominio: str) -> str:
    return (f"2026-12-07 05:30:00,000 WARNING {cadena}: página 1, intento 2/2 — HTTPSConnectionPool(host='{dominio}', "
            "port=443): Max retries exceeded with url: /wp-json/wc/store/v1/products?per_page=100&page=1 (Caused by "
            "NameResolutionError(\"<urllib3.connection.HTTPSConnection object at 0x7f3a>: Failed to resolve "
            f"'{dominio}' ([Errno -2] Name or service not known)\"))")


def test_farmashop_403_y_blackdog_sin_dominio_son_ya_conocidos_y_otro_caido_no_es_del_codigo(tmp_path):
    farma = ("2026-12-07 05:00:00,000 WARNING FarmaShop: {'cat': '2', 'pageSize': 1, 'currentPage': 1}, intento 3/3 — "
             "403 Client Error: Forbidden for url: https://tienda.farmashop.com.uy/graphql")
    error = _entrada(None, 0, estado="error", error="RuntimeError: no contestó")
    carpeta = _corrida(tmp_path, {
        "FarmaShop": (1, error, [farma]),
        "BlackDog": (1, error, [_no_resuelve("BlackDog", "www.bde.com.uy")]),
        "Electrohogar": (1, error, [_no_resuelve("Electrohogar", "electrohogar.uy")]),
    })
    farma = _juzgar(carpeta, "FarmaShop")
    assert (farma["resultado"], farma["linea"]) == (vs.YA_CONOCIDO, "403 desde la nube (bloqueo por país)")
    assert _juzgar(carpeta, "BlackDog")["resultado"] == vs.YA_CONOCIDO
    electro = _juzgar(carpeta, "Electrohogar")
    assert electro["resultado"] == vs.NO_ES_DEL_CODIGO
    assert electro["linea"] == "el sitio está caído: electrohogar.uy no resuelve"


def test_un_403_suelto_de_otra_cadena_hay_que_arreglarlo(tmp_path):
    linea = ("2026-12-07 05:00:00,000 WARNING Pigalle: {'cat': '2', 'pageSize': 1, 'currentPage': 1}, intento 3/3 — "
             "403 Client Error: Forbidden for url: https://www.pigalle.com.uy/graphql")
    carpeta = _corrida(tmp_path, {"Pigalle": (1, _entrada(None, 0, estado="error", error="RuntimeError: no contestó"),
                                              [linea])})
    assert _juzgar(carpeta, "Pigalle")["resultado"] == vs.HAY_QUE_ARREGLAR


def test_una_cadena_que_no_esta_en_la_lista_de_dominios_no_rompe_el_veredicto():
    linea = "2026-12-07 05:00:00,000 WARNING Inventada: Name or service not known"
    externo = vs.causa_externa("Inventada", [linea], [{"tipo": "corte"}], 0)
    assert externo == {"tipo": "caído", "dominios": ["su sitio"], "como": "no resuelve"}


def test_un_proxy_que_bloquea_farmashop_es_la_red_no_el_bloqueo_por_pais(tmp_path):
    linea = ("2026-12-07 05:00:00,000 WARNING FarmaShop: {'cat': '2'}, intento 3/3 — "
             f"HTTPSConnectionPool(host='tienda.farmashop.com.uy', port=443): Max retries exceeded {_PROXY}")
    carpeta = _corrida(tmp_path, {"FarmaShop": (1, _entrada(None, 0, estado="error", error="x"), [linea])})
    r = _juzgar(carpeta, "FarmaShop")
    assert r["resultado"] == vs.NO_ES_DEL_CODIGO and r["externo"]["dominios"] == ["tienda.farmashop.com.uy"]


# ── GDU, CoverCompany, el precio y la calidad ────────────────────────────

def _gdu(**extra) -> dict:
    sucursales = {"Disco Centro": {"publica": None, "vistos": None, "con_precio": None, "filas": 60000, "fallidos": []}}
    entrada = _entrada(67048, 67000, con_precio=60000, sucursales=sucursales)
    entrada["extra"] = {"sucursales_fuente": "en vivo", "cotizacion": "BROU", "cotizacion_valor": 39.5,
                        "sucursales_sin_filas": [], "sucursales_desconocidas": {}, **extra}
    return entrada


def test_gdu_completa_y_lo_que_no_la_deja_completa(tmp_path):
    brou = ("2026-12-07 04:00:05,000 WARNING GDU REST: no se pudo obtener cotización BROU (productos precioDolar) — "
            f"HTTPSConnectionPool(host='www.brou.com.uy', port=443): Max retries exceeded {_PROXY}")
    carpeta = _corrida(tmp_path, {"GDU": (0, _gdu(), [])})
    r = _juzgar(carpeta, "GDU")
    assert r["resultado"] == vs.COMPLETA, r["motivos"]
    assert r["linea"] == "67.000 de 67.048 productos (99,9 %); 1 sucursal; dólares con la cotización BROU"

    carpeta = _corrida(tmp_path, {"GDU": (0, _gdu(sucursales_desconocidas={"3116": 500}), [])})
    r = _juzgar(carpeta, "GDU")
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR and "3116 (500 productos)" in r["linea"]

    carpeta = _corrida(tmp_path, {"GDU": (0, _gdu(cotizacion="respaldo", cotizacion_valor=40.0), [])})
    r = _juzgar(carpeta, "GDU")
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR and "«respaldo» (40,0)" in r["linea"]
    # Si el BROU estaba bloqueado por la red, no es del código: hay que habilitar el dominio.
    carpeta = _corrida(tmp_path, {"GDU": (0, _gdu(cotizacion="respaldo", cotizacion_valor=40.0), [brou])})
    r = _juzgar(carpeta, "GDU")
    assert r["resultado"] == vs.NO_ES_DEL_CODIGO and r["externo"]["dominios"] == ["www.brou.com.uy"]
    # Pero si además falta algo que el BROU no explica, hay que arreglarlo.
    carpeta = _corrida(tmp_path, {"GDU": (0, _gdu(cotizacion="respaldo", sucursales_desconocidas={"3116": 5}), [brou])})
    assert _juzgar(carpeta, "GDU")["resultado"] == vs.HAY_QUE_ARREGLAR


def test_covercompany_sin_total_completa_si_la_lista_termino_sola(tmp_path):
    carpeta = _corrida(tmp_path, {"CoverCompany": (0, _entrada(None, 900, 880, fin="natural"), [])})
    r = _juzgar(carpeta, "CoverCompany")
    assert r["resultado"] == vs.COMPLETA
    assert r["linea"] == "900 productos, 880 con precio; la lista terminó sola"
    carpeta = _corrida(tmp_path, {"CoverCompany": (0, _entrada(None, 600, 590, fin="error",
                                                               fallidos=["página 3", "página 4", "página 5"]), [])})
    r = _juzgar(carpeta, "CoverCompany")
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR and "la lista no terminó sola (fin: error)" in r["linea"]


def test_casi_todo_sin_precio_hay_que_arreglarlo(tmp_path):
    carpeta = _corrida(tmp_path, {"LOi": (0, _entrada(3091, 3091, con_precio=120), [])})
    r = _juzgar(carpeta, "LOi")
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR
    assert r["linea"] == "casi todo vino sin precio: 120 de 3.091 (3,8 %): ¿cambió el campo?"


def _fila(sku, precio=100.0, moneda="UYU", lista=None, sucursal="Salto"):
    return {"cadena": "Ta-Ta", "sucursal": sucursal, "sku": sku, "nombre": f"Producto {sku}", "precio": precio,
            "precio_lista": lista, "moneda": moneda}


def test_la_calidad_corta_con_precios_invalidos_monedas_raras_o_repetidos(tmp_path):
    entrada = _tata({"Salto": _sucursal(5, 5)})
    filas = [_fila("1"), _fila("2", precio=None), _fila("3", moneda="EUR"), _fila("4"), _fila("4"),
             _fila("5", lista=90.0)]
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, entrada, [])}, jsonl={"Ta-Ta": filas})
    r = _juzgar(carpeta, "Ta-Ta")
    assert r["resultado"] == vs.HAY_QUE_ARREGLAR
    c = r["calidad"]
    assert (c["filas"], c["precio_invalido"], c["repetidos"], c["lista_menor"]) == (6, 1, 1, 1)
    assert c["monedas"] == {"UYU": 5, "EUR": 1}
    assert len([m for m in r["motivos"] if m["tipo"] == "calidad"]) == 3
    # lista_menor solo avisa
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, entrada, [])}, jsonl={"Ta-Ta": [_fila("1"), _fila("2", lista=50.0)]})
    r = _juzgar(carpeta, "Ta-Ta")
    assert r["resultado"] == vs.COMPLETA and r["calidad"]["avisos"]
    assert _juzgar(carpeta, "Ta-Ta", con_calidad=False)["calidad"] is None


# ── Toda la corrida ──────────────────────────────────────────────────────

def test_con_limite_paginas_es_limitada_y_sale_3(tmp_path):
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, _tata({"Salto": _sucursal(1000, 100)}), []),
                                  "LOi": (1, None, [])},
                       antes=["=== Con LIMITE_PAGINAS=1: para probar (el veredicto no juzga la cobertura)"])
    r = _juzgar(carpeta, "Ta-Ta")
    assert r["resultado"] == vs.LIMITADA
    assert vs.main(["--dir", str(carpeta), "--cadenas", "Ta-Ta", "LOi", "--sin-calidad"]) == 3


def _sin_modulo(cadena: str) -> list[str]:
    return ["Traceback (most recent call last):", "  File \"scripts/scrapeo_total.py\", line 61, in <module>",
            "ModuleNotFoundError: No module named 'requests'"]


def test_si_no_se_instalaron_las_dependencias_es_un_solo_resultado(tmp_path, capsys):
    pip = ["WARNING: Retrying (Retry(total=4)) after connection broken by 'ProxyError('Cannot connect to proxy.', "
           "OSError('Tunnel connection failed: 403 Forbidden'))': /simple/openpyxl/",
           "ERROR: Could not find a version that satisfies the requirement openpyxl (from versions: none)"]
    carpeta = _corrida(tmp_path, {c: (1, None, _sin_modulo(c)) for c in vs.CADENAS},
                       antes=["=== Instalando (Python 3.11.9) 04:00:00",
                              "!!! no se pudieron instalar las dependencias (ver /tmp/precios/pip.log)"], pip=pip)
    pedidos = tmp_path / "pedidos"
    codigo = vs.main(["--dir", str(carpeta), "--pedidos", str(pedidos), "--fecha", "2026-12-07"])
    salida = capsys.readouterr().out.splitlines()
    assert codigo == 2
    assert salida[0].startswith("Todas: NO ES DEL CÓDIGO — no se pudieron instalar las dependencias: la red del "
                                "entorno no deja pasar pypi.org")
    assert not list(pedidos.glob("*.md"))   # lo de afuera no abre pedidos


def test_todas_fallando_igual_es_un_solo_pedido(tmp_path):
    error = _entrada(None, 0, estado="error", error="ModuleNotFoundError: No module named 'lxml'")
    carpeta = _corrida(tmp_path, {c: (1, error, []) for c in ("GDU", "Ta-Ta", "LOi")})
    pedidos = tmp_path / "pedidos"
    codigo = vs.main(["--dir", str(carpeta), "--cadenas", "GDU", "Ta-Ta", "LOi", "--pedidos", str(pedidos),
                      "--fecha", "2026-12-07"])
    assert codigo == 1
    assert [p.name for p in pedidos.glob("*.md")] == ["2026-12-07-todas.md"]
    texto = (pedidos / "2026-12-07-todas.md").read_text(encoding="utf-8")
    assert texto.startswith("# 🔧 Todas las cadenas · 07/12/2026")
    assert "las 3 cadenas fallaron con el mismo error: ModuleNotFoundError: No module named 'lxml'" in texto


def test_comparar_marca_la_sucursal_que_bajo_contra_el_lunes(tmp_path):
    pedido = tmp_path / "pedido.md"
    pedido.write_text("# 🔧 Ta-Ta\n\n<!-- numeros-del-lunes: " + json.dumps(
        {"cadena": "Ta-Ta", "sucursales": {"Salto": {"vistos": 1000}, "Rocha": {"vistos": 1000}}}) + " -->\n",
        encoding="utf-8")
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, _tata({"Salto": _sucursal(1000, 1000), "Rocha": _sucursal(990, 985)}),
                                            [])})
    sin = _juzgar(carpeta, "Ta-Ta")
    con = _juzgar(carpeta, "Ta-Ta", lunes=vs.leer_numeros(pedido))
    assert sin["resultado"] == vs.COMPLETA       # Rocha pasa el 99 % de lo que publica hoy…
    assert con["resultado"] == vs.HAY_QUE_ARREGLAR   # …pero tiene menos que el lunes
    assert con["linea"] == "Rocha: 985 contra 1.000 el lunes"


def test_los_codigos_de_salida(tmp_path):
    error = _entrada(None, 0, estado="error", error="RuntimeError: x")
    farma = ("2026-12-07 05:00:00,000 WARNING FarmaShop: intento 3/3 — 403 Client Error: Forbidden for url: "
             "https://tienda.farmashop.com.uy/graphql")
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, _tata({"Salto": _sucursal(10, 10)}), []),
                                  "Pigalle": (0, _entrada(100, 50), []),
                                  "FarmaShop": (1, error, [farma])})
    base = ["--dir", str(carpeta), "--sin-calidad", "--cadenas"]
    assert vs.main(base + ["Ta-Ta"]) == 0
    assert vs.main(base + ["Ta-Ta", "Pigalle", "FarmaShop"]) == 1
    assert vs.main(base + ["Ta-Ta", "FarmaShop"]) == 2
    assert vs.main(base + ["Ta-Ta", "LOi"]) == 2          # LOi no corrió
    assert vs.main(["--dir", str(tmp_path / "no-existe")]) == 3


# ── Los pedidos técnicos ─────────────────────────────────────────────────

def test_el_pedido_no_trae_precios_ni_productos_ni_direcciones(tmp_path):
    raros = [{"cadena": "Ta-Ta", "sucursal": "Rocha", "sku": f"ZQX{i}", "nombre": f"Yerba Inconfundible Zqx {i}",
              "precio": 987654.32, "precio_lista": None, "moneda": "UYU",
              "url": "https://www.tata.com.uy/yerba-inconfundible-zqx/p"} for i in range(3)]
    direccion = "alguien" + chr(64) + "ejemplo.test"
    tramo = ["2026-12-07 04:10:00,000 WARNING Ta-Ta Rocha: almacen no contestó",
             f"2026-12-07 04:11:00,000 WARNING Ta-Ta: un aviso que trae {direccion} por error"]
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, _tata({"Rocha": _sucursal(1000, 3)}), tramo)}, jsonl={"Ta-Ta": raros})
    pedidos = tmp_path / "pedidos"
    assert vs.main(["--dir", str(carpeta), "--cadenas", "Ta-Ta", "--pedidos", str(pedidos), "--fecha",
                    "2026-12-07"]) == 1
    texto = (pedidos / "2026-12-07-ta-ta.md").read_text(encoding="utf-8")
    for prohibido in ("Inconfundible", "ZQX", "987654", "987.654", "yerba", chr(64)):
        assert prohibido not in texto
    assert texto.startswith("# 🔧 Ta-Ta · 07/12/2026\n\n- **Estado:** abierto\n- **Vueltas:** 0 de 3")
    assert "HAY QUE ARREGLAR — Rocha 3 de 1.000 (0,3 %)." in texto
    assert "04:10:00 WARNING Ta-Ta Rocha: almacen no contestó" in texto
    assert ("--comparar " + (pedidos / "2026-12-07-ta-ta.md").as_posix()) in texto
    numeros = vs.leer_numeros(pedidos / "2026-12-07-ta-ta.md")
    assert numeros["sucursales"]["Rocha"] == {"publica": 1000, "vistos": 3, "con_precio": 3, "filas": 3}


def _pedido(carpeta: Path, nombre: str, estado: str, visto: str) -> Path:
    carpeta.mkdir(exist_ok=True)
    ruta = carpeta / nombre
    ruta.write_text(f"# 🔧 x\n\n- **Estado:** {estado}\n- **Vueltas:** 1 de 3\n- **Visto:** {visto}\n\n## Vueltas\n",
                    encoding="utf-8")
    return ruta


def test_no_duplica_pedidos_y_cierra_los_publicados_que_salieron_completos(tmp_path):
    pedidos = tmp_path / "pedidos"
    abierto = _pedido(pedidos, "2026-11-30-ta-ta.md", "reintentar", "30/11")
    publicado_ok = _pedido(pedidos, "2026-11-16-eldorado.md", "publicado", "16/11")
    publicado_mal = _pedido(pedidos, "2026-11-23-loi.md", "publicado", "23/11")
    viejo = _pedido(pedidos, "2026-10-26-pigalle.md", "trabado", "26/10")
    carpeta = _corrida(tmp_path, {
        "Ta-Ta": (0, _tata({"Rocha": _sucursal(1000, 10)}), []),
        "ElDorado": (0, _tata({"Rocha": _sucursal(1000, 1000)}), []),
        "LOi": (0, _entrada(3000, 2000), []),
        "Pigalle": (0, _entrada(7000, 6000), []),
    })
    vs.main(["--dir", str(carpeta), "--cadenas", "Ta-Ta", "ElDorado", "LOi", "Pigalle", "--pedidos", str(pedidos),
             "--fecha", "2026-12-07", "--sin-calidad"])
    # Ta-Ta: ya tenía uno sin cerrar, de hace una semana: solo se suma la fecha.
    assert "- **Visto:** 30/11, 07/12" in abierto.read_text(encoding="utf-8")
    assert not (pedidos / "2026-12-07-ta-ta.md").exists()
    # El Dorado salió completa: el arreglo publicado queda cerrado.
    assert "- **Estado:** cerrado (salió completa el 07/12/2026)" in publicado_ok.read_text(encoding="utf-8")
    # LOi tenía el arreglo publicado y volvió a fallar: se cierra diciéndolo y se abre otro.
    assert "volvió a fallar: sigue en 2026-12-07-loi.md" in publicado_mal.read_text(encoding="utf-8")
    assert (pedidos / "2026-12-07-loi.md").exists()
    # Pigalle tenía uno de hace más de 4 semanas: va uno nuevo.
    assert (pedidos / "2026-12-07-pigalle.md").exists()
    assert "- **Visto:** 26/10\n" in viejo.read_text(encoding="utf-8")


# ── La entrega ───────────────────────────────────────────────────────────

def test_la_entrega_dice_como_salio_la_subida(tmp_path):
    entrada = _tata({"Salto": _sucursal(10, 10)})
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, entrada, [])},
                       despues=["=== Excel por sucursal 05:00:00", "=== Subida al Storage 05:01:00",
                                "!!! no se pudieron subir los Excel (ver subir.log)", "=== Listo 05:02:00"])
    (carpeta / "subir.log").write_text(
        "2026-12-07 05:01:02,000 INFO Borrados 13 archivos\nbotocore.exceptions.EndpointConnectionError: Could not "
        f"connect to the endpoint URL: https://proyecto.supabase.co/storage/v1/s3 {_PROXY}\n", encoding="utf-8")
    e = vs.entrega(vs.Corrida(carpeta))
    assert e["subida"]["estado"] == "falló" and e["subida"]["dominios"] == ["proyecto.supabase.co"]
    (carpeta / "excel").mkdir()
    (carpeta / "excel" / "links.json").write_text(json.dumps({"archivos": [{"url": "x"}, {"url": "y"}]}),
                                                  encoding="utf-8")
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, entrada, [])},
                       despues=["=== Excel por sucursal 05:00:00", "=== Subida al Storage 05:01:00", "=== Listo"])
    assert vs.entrega(vs.Corrida(carpeta))["subida"] == {"estado": "ok", "links": 2}
    carpeta = _corrida(tmp_path, {"Ta-Ta": (0, entrada, [])},
                       despues=["=== Sin subida: corrida parcial (la subida reemplaza los archivos de toda la semana)"])
    assert vs.entrega(vs.Corrida(carpeta))["subida"]["estado"] == "parcial, no se sube"
